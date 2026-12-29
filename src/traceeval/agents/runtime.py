"""The instrumented agent loop shared by all reference agents."""

from __future__ import annotations

import json
import time
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel, Field

from traceeval import instrumentation as otel
from traceeval import semconv as sc
from traceeval.agents.config import AgentConfig
from traceeval.agents.models import ChatModel, ModelReply, build_model
from traceeval.agents.text import LexicalIndex
from traceeval.agents.tools import CATALOG, ToolError, TransientToolError, World


class ToolCallRecord(BaseModel):
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    status: str = "ok"
    attempts: int = 1
    error: str | None = None
    duration_ms: float = 0.0


class AgentResult(BaseModel):
    output: str = ""
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    documents: list[str] = Field(default_factory=list)
    context: list[str] = Field(default_factory=list)
    state: dict[str, Any] = Field(default_factory=dict)
    steps: int = 0
    model_calls: int = 0
    input_tokens: int | None = None
    output_tokens: int | None = None
    latency_ms: float = 0.0
    model_compute_ms: float | None = None
    time_to_first_token_ms: float | None = None
    model_digest: str | None = None
    error: str | None = None
    trace_id: str | None = None


class Agent:
    """Runs one request under tracing. Failures are returned, not raised."""

    def __init__(
        self,
        config: AgentConfig,
        *,
        documents: Sequence[dict[str, str]] = (),
        schemas: dict[str, dict[str, Any]] | None = None,
        model: ChatModel | None = None,
    ) -> None:
        unknown = set(config.tools) - set(CATALOG)
        if unknown:
            raise ValueError(f"unknown tools: {sorted(unknown)}")
        self.config = config
        self._model = model or build_model(config)
        self._documents = list(documents)
        self._schema = (schemas or {}).get("support_reply") if config.suite == "support" else None
        weight = config.retrieval.title_weight if config.retrieval else 1
        self._index = LexicalIndex([" ".join([d["title"]] * weight + [d["text"]]) for d in self._documents])
        self._tools = [CATALOG[n].definition(n, d) for n, d in config.tools.items()]

    def run(self, text: str, *, correlation_id: str | None = None) -> AgentResult:
        result = AgentResult()
        world = World()
        started = time.perf_counter()
        try:
            with otel.agent_span(
                self.config.name,
                version=self.config.version,
                config_hash=self.config.hash,
                correlation_id=correlation_id,
            ) as span:
                result.trace_id = f"{span.get_span_context().trace_id:032x}"
                self._loop(text, result, world)
                otel.set_attributes(
                    span, {sc.INPUT_TOKENS: result.input_tokens, sc.OUTPUT_TOKENS: result.output_tokens}
                )
        except Exception as error:
            result.error = f"{type(error).__name__}: {error}"
        result.latency_ms = (time.perf_counter() - started) * 1000
        result.state = world.snapshot()
        return result

    def _loop(self, text: str, result: AgentResult, world: World) -> None:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self.config.prompt.text},
            {"role": "user", "content": self._with_context(text, result) if self.config.retrieval else text},
        ]
        for _ in range(self.config.max_steps):
            result.steps += 1
            reply = self._call_model(messages, result)
            if not reply.tool_calls:
                with otel.span(
                    "generate_response", attributes={sc.KIND: "response", sc.OUTPUT_MESSAGES: reply.content}
                ):
                    result.output = reply.content.strip()
                return
            messages.append(
                {
                    "role": "assistant",
                    "content": reply.content,
                    "tool_calls": [
                        {
                            **({"id": c["id"]} if c.get("id") else {}),
                            "function": {"name": c["name"], "arguments": c["arguments"]},
                        }
                        for c in reply.tool_calls
                    ],
                }
            )
            for call in reply.tool_calls:
                payload = self._execute(call, result, world)
                messages.append(
                    {
                        "role": "tool",
                        "content": json.dumps(payload),
                        "tool_name": call["name"],
                        **({"tool_call_id": call["id"]} if call.get("id") else {}),
                    }
                )
        raise RuntimeError(f"stopped after {self.config.max_steps} steps without a final answer")

    def _with_context(self, question: str, result: AgentResult) -> str:
        retrieval = self.config.retrieval
        if retrieval is None:
            return question
        with otel.retrieval_span(question, top_k=retrieval.top_k) as span:
            scores = self._index.scores(question)
            ranked = sorted(range(len(scores)), key=lambda i: (-scores[i], i))[: retrieval.top_k]
            hits = [self._documents[i] for i in ranked if scores[i] >= retrieval.min_score]
            result.documents = [d["id"] for d in hits]
            result.context = [f"[{d['id']}] {d['title']}\n{d['text']}" for d in hits]
            otel.set_attributes(span, {sc.DOCUMENT_IDS: result.documents, sc.RETRIEVAL_DOCUMENTS: result.context})
        context = "\n\n".join(result.context) or "(no matching documents)"
        return f"Handbook extracts:\n\n{context}\n\nQuestion: {question}"

    def _call_model(self, messages: list[dict[str, Any]], result: AgentResult) -> ModelReply:
        config = self.config
        # Constrained JSON would block tool calls, so it applies only after a tool result.
        final_turn = any(m["role"] == "tool" for m in messages)
        schema = self._schema if (config.is_fixture or final_turn) else None
        tools = self._tools if (config.is_fixture or not (self._schema and final_turn)) else None
        with otel.model_span(
            config.model.id,
            provider="traceeval.fixture" if config.is_fixture else self._model.provider,
            prompt_name=config.prompt.name,
            prompt_version=config.prompt.version,
            temperature=config.params.temperature,
            seed=config.params.seed,
            is_fixture=config.is_fixture,
        ) as span:
            otel.set_attributes(span, {sc.INPUT_MESSAGES: messages})
            result.model_calls += 1
            reply = self._model.chat(messages, params=config.params, tools=tools or None, schema=schema)
            otel.record_usage(
                span,
                input_tokens=reply.input_tokens,
                output_tokens=reply.output_tokens,
                response_model=reply.model,
                finish_reason=reply.finish_reason,
                time_to_first_token_ms=reply.time_to_first_token_ms,
            )
            otel.set_attributes(
                span,
                {
                    sc.OUTPUT_MESSAGES: reply.content or None,
                    sc.SELECTED_TOOLS: [c["name"] for c in reply.tool_calls] or None,
                },
            )
        if reply.input_tokens is not None:
            result.input_tokens = (result.input_tokens or 0) + reply.input_tokens
        if reply.output_tokens is not None:
            result.output_tokens = (result.output_tokens or 0) + reply.output_tokens
        if reply.compute_ms is not None:
            result.model_compute_ms = (result.model_compute_ms or 0) + reply.compute_ms
        if result.time_to_first_token_ms is None:
            result.time_to_first_token_ms = reply.time_to_first_token_ms
        result.model_digest = reply.model_digest or result.model_digest
        return reply

    def _execute(self, call: dict[str, Any], result: AgentResult, world: World) -> dict[str, Any]:
        """Run one tool, retrying transient failures. Errors go back to the model."""
        name = call["name"]
        arguments = call["arguments"] if isinstance(call["arguments"], dict) else {}
        record = ToolCallRecord(name=name, arguments=arguments)
        result.tool_calls.append(record)
        started = time.perf_counter()
        payload: dict[str, Any] = {}
        for attempt in range(1, self.config.retry.max_attempts + 1):
            record.attempts = attempt
            try:
                with otel.tool_span(name, arguments=arguments, call_id=call.get("id"), attempt=attempt) as span:
                    if name not in self.config.tools:
                        raise ToolError(f"tool {name} is not available")
                    tool = CATALOG[name]
                    payload = tool.function(world, **tool.check(arguments))
                    otel.set_attributes(span, {sc.TOOL_RESULT: payload})
                record.status, record.error = "ok", None
                break
            except ToolError as error:
                record.status, record.error = "error", str(error)
                payload = {"error": str(error)}
                if not isinstance(error, TransientToolError):
                    break
        record.duration_ms = (time.perf_counter() - started) * 1000
        return payload
