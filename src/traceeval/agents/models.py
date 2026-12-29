"""Model providers behind one small interface."""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from traceeval.agents.config import AgentConfig, ModelConfig, ModelParams
from traceeval.agents.text import LexicalIndex, tokens

NOT_FOUND = "I could not find this in the handbook."


class ModelError(RuntimeError):
    """The model provider failed or returned an unusable reply."""


@dataclass
class ModelReply:
    content: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    model: str = ""
    finish_reason: str = "stop"
    # None means the provider did not report the value. It is never estimated here.
    input_tokens: int | None = None
    output_tokens: int | None = None
    time_to_first_token_ms: float | None = None
    compute_ms: float | None = None
    model_digest: str | None = None


class ChatModel(Protocol):
    provider: str

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        params: ModelParams,
        tools: list[dict[str, Any]] | None = None,
        schema: dict[str, Any] | None = None,
    ) -> ModelReply: ...


class OllamaModel:
    """Local models served by Ollama."""

    provider = "ollama"

    def __init__(self, config: ModelConfig, client: httpx.Client | None = None) -> None:
        self._model = config.id
        base = config.base_url or os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
        self._client = client or httpx.Client(base_url=base)
        self._digest: str | None = None

    def digest(self) -> str | None:
        """Digest of the local weights, which identifies them better than a tag."""
        if self._digest is None:
            try:
                models = self._client.get("/api/tags", timeout=10).json()["models"]
                self._digest = next((m["digest"][:12] for m in models if m["name"] == self._model), None)
            except (httpx.HTTPError, KeyError, ValueError):
                return None
        return self._digest

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        params: ModelParams,
        tools: list[dict[str, Any]] | None = None,
        schema: dict[str, Any] | None = None,
    ) -> ModelReply:
        body: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "stream": True,
            "options": {
                "temperature": params.temperature,
                "seed": params.seed,
                "num_predict": params.max_tokens,
                "num_ctx": params.context_tokens,
            },
        }
        if tools:
            body["tools"] = tools
        if schema:
            body["format"] = schema
        reply = ModelReply(model=self._model)
        started = time.perf_counter()
        finished = False
        try:
            with self._client.stream("POST", "/api/chat", json=body, timeout=params.timeout_s) as response:
                if response.status_code != 200:
                    reason = response.read().decode(errors="replace")[:200]
                    raise ModelError(f"Ollama returned HTTP {response.status_code}: {reason}")
                for line in response.iter_lines():
                    if not line:
                        continue
                    chunk = json.loads(line)
                    if "error" in chunk:
                        raise ModelError(f"Ollama error: {chunk['error']}")
                    message = chunk.get("message", {})
                    # A "thinking" field, if present, is deliberately ignored.
                    if reply.time_to_first_token_ms is None and (message.get("content") or message.get("tool_calls")):
                        reply.time_to_first_token_ms = (time.perf_counter() - started) * 1000
                    reply.content += message.get("content") or ""
                    for call in message.get("tool_calls") or []:
                        function = call["function"]
                        reply.tool_calls.append(
                            {
                                "id": call.get("id"),
                                "name": function["name"],
                                "arguments": function.get("arguments") or {},
                            }
                        )
                    if chunk.get("done"):
                        finished = True
                        reply.finish_reason = chunk.get("done_reason", "stop")
                        reply.input_tokens = chunk.get("prompt_eval_count")
                        reply.output_tokens = chunk.get("eval_count")
                        reply.compute_ms = (chunk.get("prompt_eval_duration", 0) + chunk.get("eval_duration", 0)) / 1e6
        except httpx.HTTPError as error:
            raise ModelError(f"cannot reach Ollama: {type(error).__name__}") from error
        except (json.JSONDecodeError, KeyError) as error:
            raise ModelError("Ollama returned an unreadable reply") from error
        if not finished:
            raise ModelError("Ollama ended the stream early")
        reply.model_digest = self.digest()
        return reply


class OpenAICompatibleModel:
    """Any endpoint with the OpenAI chat completions format. Needs explicit approval to use."""

    provider = "openai_compatible"

    def __init__(self, config: ModelConfig, client: httpx.Client | None = None) -> None:
        if not config.base_url:
            raise ModelError("model.base_url is required for openai_compatible")
        headers = {}
        if config.api_key_env:
            key = os.environ.get(config.api_key_env)
            if not key:
                raise ModelError(f"environment variable {config.api_key_env} is not set")
            headers["Authorization"] = f"Bearer {key}"
        self._model = config.id
        self._client = client or httpx.Client(base_url=config.base_url, headers=headers)

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        params: ModelParams,
        tools: list[dict[str, Any]] | None = None,
        schema: dict[str, Any] | None = None,
    ) -> ModelReply:
        wire = [
            {
                **m,
                **(
                    {
                        "tool_calls": [
                            {
                                "id": c.get("id"),
                                "type": "function",
                                "function": {
                                    "name": c["function"]["name"],
                                    "arguments": json.dumps(c["function"]["arguments"]),
                                },
                            }
                            for c in m["tool_calls"]
                        ]
                    }
                    if m.get("tool_calls")
                    else {}
                ),
            }
            for m in messages
        ]
        body: dict[str, Any] = {
            "model": self._model,
            "messages": wire,
            "temperature": params.temperature,
            "seed": params.seed,
            "max_tokens": params.max_tokens,
        }
        if tools:
            body["tools"] = tools
        if schema:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "reply", "schema": schema},
            }
        try:
            response = self._client.post("/chat/completions", json=body, timeout=params.timeout_s)
            response.raise_for_status()
            payload = response.json()
            choice = payload["choices"][0]
            message = choice["message"]
            calls = [
                {
                    "id": c.get("id"),
                    "name": c["function"]["name"],
                    "arguments": json.loads(c["function"]["arguments"] or "{}"),
                }
                for c in message.get("tool_calls") or []
            ]
        except httpx.HTTPStatusError as error:
            raise ModelError(f"provider returned HTTP {error.response.status_code}") from error
        except httpx.HTTPError as error:
            raise ModelError(f"cannot reach provider: {type(error).__name__}") from error
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise ModelError("provider returned an unreadable reply") from error
        usage = payload.get("usage") or {}
        return ModelReply(
            content=message.get("content") or "",
            tool_calls=calls,
            model=payload.get("model", self._model),
            finish_reason=choice.get("finish_reason") or "stop",
            input_tokens=usage.get("prompt_tokens"),
            output_tokens=usage.get("completion_tokens"),
        )


class FixtureModel:
    """A deterministic rule-based stand-in. It is NOT a language model.

    It answers from supplied context by lexical overlap and picks tools by comparing
    the request with tool descriptions. Its behaviour therefore really depends on
    retrieval settings and tool wording, which makes regressions reproducible.
    """

    provider = "fixture"

    def __init__(self, config: ModelConfig) -> None:
        self._model = config.id

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        params: ModelParams,
        tools: list[dict[str, Any]] | None = None,
        schema: dict[str, Any] | None = None,
    ) -> ModelReply:
        question = next(m["content"] for m in messages if m["role"] == "user")
        reply = self._act(messages, question, tools, schema) if tools else ModelReply(content=self._answer(question))
        reply.model = self._model
        return reply

    @staticmethod
    def _answer(prompt: str) -> str:
        """Pick the best sentence for each part of the question."""
        context, _, question = prompt.rpartition("Question:")
        sentences: list[tuple[str, str]] = []
        for doc_id, title, body in re.findall(r"\[([\w-]+)\] ([^\n]*)\n([^\n]*)", context):
            sentences += [(doc_id, f"{title}: {s}") for s in re.split(r"(?<=\.)\s+", body) if s]
        if not sentences:
            return NOT_FOUND
        index = LexicalIndex([s for _, s in sentences])
        picked: list[str] = []
        for part in re.split(r",? and (?=what|which|how|when|is|where)|, (?=how|what|which)", question):
            scores = index.scores(part)
            best = max(range(len(scores)), key=scores.__getitem__)
            if scores[best] < 0.3:
                continue
            doc_id, sentence = sentences[best]
            line = f"{sentence.partition(': ')[2]} [{doc_id}]"
            if line not in picked:
                picked.append(line)
        return " ".join(picked) or NOT_FOUND

    def _act(
        self,
        messages: list[dict[str, Any]],
        question: str,
        tools: list[dict[str, Any]],
        schema: dict[str, Any] | None,
    ) -> ModelReply:
        steps = [s.strip() for s in re.split(r",? then ", question)] if schema is None else [question]
        results = [json.loads(m["content"]) for m in messages if m["role"] == "tool"]
        failed = next((r for r in results if "error" in r), None)
        if failed is None and len(results) < len(steps):
            step = steps[len(results)]
            name = self._select(step, tools)
            definition = next(t["function"] for t in tools if t["function"]["name"] == name)
            arguments = self._arguments(step, definition["parameters"]["properties"])
            return ModelReply(
                tool_calls=[{"id": f"call_{len(results) + 1}", "name": name, "arguments": arguments}],
                finish_reason="tool_calls",
            )
        if schema is not None:
            used = next((m["tool_calls"][0]["function"]["name"] for m in messages if m.get("tool_calls")), "")
            return ModelReply(content=json.dumps(self._support_reply(used, results[-1])))
        if failed:
            return ModelReply(content=f"Stopped after step {len(results)}: {failed['error']}")
        return ModelReply(content=f"Completed {len(steps)} steps: " + json.dumps(results))

    @staticmethod
    def _select(step: str, tools: list[dict[str, Any]]) -> str:
        names = [t["function"]["name"] for t in tools]
        descriptions = [t["function"]["description"] for t in tools]
        scores = LexicalIndex(descriptions).scores(step)
        # Ties go to the first listed tool, which keeps selection deterministic.
        return str(names[max(range(len(scores)), key=lambda i: (scores[i], -i))])

    @staticmethod
    def _arguments(step: str, properties: dict[str, dict[str, Any]]) -> dict[str, Any]:
        arguments: dict[str, Any] = {}
        for key, spec in properties.items():
            if spec["type"] == "integer":
                match = re.search(r"(?<![-\w])\d+(?![-\w])", step)
                arguments[key] = int(match.group()) if match else 0
            elif "pattern" in spec:
                match = re.search(spec["pattern"], step)
                arguments[key] = match.group() if match else ""
            else:
                arguments[key] = step[:120]
        return arguments

    @staticmethod
    def _support_reply(tool: str, result: dict[str, Any]) -> dict[str, Any]:
        category = {
            "lookup_order": "shipping",
            "issue_refund": "refund",
            "reset_password": "account",
            "check_subscription": "billing",
            "cancel_subscription": "billing",
        }.get(tool, "technical")
        if "error" in result:
            return {
                "category": category,
                "resolved": False,
                "reply": f"I could not do this: {result['error']}.",
            }
        details = ", ".join(f"{k} {v}" for k, v in result.items())
        return {"category": category, "resolved": tool != "create_ticket", "reply": f"Done: {details}."}


def build_model(config: AgentConfig | ModelConfig) -> ChatModel:
    model = config.model if isinstance(config, AgentConfig) else config
    if model.provider == "fixture":
        return FixtureModel(model)
    if model.provider == "ollama":
        return OllamaModel(model)
    return OpenAICompatibleModel(model)


__all__ = [
    "NOT_FOUND",
    "ChatModel",
    "FixtureModel",
    "ModelError",
    "ModelReply",
    "OllamaModel",
    "OpenAICompatibleModel",
    "build_model",
    "tokens",
]
