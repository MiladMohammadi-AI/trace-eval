"""Run evaluation cases and produce a self-describing run record."""

from __future__ import annotations

import os
import platform
import secrets
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from importlib import metadata
from typing import Any

from pydantic import BaseModel, Field

from traceeval import instrumentation as otel
from traceeval import semconv as sc
from traceeval.agents import Agent, AgentConfig, AgentResult
from traceeval.costs import Budget
from traceeval.datasets import Case, Dataset, DatasetError, Split, check_prompt_leakage
from traceeval.evaluators import EvaluationContext, EvaluationResult, evaluate_case, evaluator_set_hash
from traceeval.judge import Judge, JudgeRecord
from traceeval.stats import quantile
from traceeval.versions import content_hash

RUN_FORMAT = 1


class HeldoutError(DatasetError):
    """Held-out cases were requested without the explicit flag."""


class CaseResult(BaseModel):
    case_id: str
    repeat: int = 0
    input: str
    tags: list[str] = Field(default_factory=list)
    result: AgentResult
    evaluations: list[EvaluationResult]
    judge: JudgeRecord | None = None
    estimated_cost_usd: float | None = None

    @property
    def success(self) -> bool:
        return self.result.error is None and bool(self.evaluations) and all(e.passed for e in self.evaluations)

    @property
    def score(self) -> float:
        if self.result.error or not self.evaluations:
            return 0.0
        return sum(e.score for e in self.evaluations) / len(self.evaluations)


class Metric(BaseModel):
    value: float | None
    unit: str
    samples: int
    missing: int = 0


class RunRecord(BaseModel):
    format: int = RUN_FORMAT
    run_id: str
    created_at: str
    status: str = "completed"
    agent: dict[str, Any]
    dataset: dict[str, Any]
    evaluators: dict[str, Any]
    judge: dict[str, Any] | None = None
    execution_kind: str
    environment: dict[str, Any]
    repeats: int
    budget: dict[str, Any] = Field(default_factory=dict)
    cases: list[CaseResult]
    metrics: dict[str, Metric] = Field(default_factory=dict)


def environment() -> dict[str, Any]:
    """Describe the machine without a hostname or user name."""
    details = {
        "os": platform.system(),
        "os_release": platform.release(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
        "python": platform.python_version(),
        "traceeval": metadata.version("traceeval"),
    }
    return {**details, "fingerprint": content_hash(details, 12)}


def _rate(values: Sequence[bool | float], unit: str = "ratio", missing: int = 0) -> Metric:
    return Metric(value=sum(values) / len(values) if values else None, unit=unit, samples=len(values), missing=missing)


def compute_metrics(cases: Sequence[CaseResult]) -> dict[str, Metric]:
    """Aggregate metrics. Values that were not reported stay ``None``."""

    def passed(evaluator: str) -> list[bool]:
        return [e.passed for c in cases for e in c.evaluations if e.evaluator == evaluator]

    structured = [
        all(e.passed for e in c.evaluations if e.evaluator in {"json_valid", "json_schema"})
        for c in cases
        if any(e.evaluator == "json_valid" for e in c.evaluations)
    ]
    completed = [c.result for c in cases if c.result.error is None]

    def percentile(attribute: str, q: float) -> Metric:
        values = [v for r in completed if (v := getattr(r, attribute)) is not None]
        return Metric(value=quantile(values, q), unit="ms", samples=len(values), missing=len(cases) - len(values))

    def total(values: list[float | None], unit: str) -> Metric:
        known = [v for v in values if v is not None]
        # A partial sum would understate usage, so any gap makes the total unknown.
        value = sum(known) if known and len(known) == len(values) else None
        return Metric(value=value, unit=unit, samples=len(known), missing=len(values) - len(known))

    judged = [c.judge for c in cases if c.judge is not None]
    good = [j for j in judged if j.status == "ok" and j.mean_score is not None]
    metrics = {
        "task_success_rate": _rate([c.success for c in cases]),
        "mean_score": _rate([c.score for c in cases], "score"),
        "tool_selection_accuracy": _rate(passed("tool_selection")),
        "structured_output_validity": _rate(structured),
        "citation_accuracy": _rate(passed("citations")),
        "fact_accuracy": _rate(passed("reference_facts")),
        "error_rate": _rate([c.result.error is not None for c in cases]),
        "latency_p50_ms": percentile("latency_ms", 0.5),
        "latency_p95_ms": percentile("latency_ms", 0.95),
        "model_compute_p50_ms": percentile("model_compute_ms", 0.5),
        "time_to_first_token_p50_ms": percentile("time_to_first_token_ms", 0.5),
        "input_tokens": total([c.result.input_tokens for c in cases], "tokens"),
        "output_tokens": total([c.result.output_tokens for c in cases], "tokens"),
        "model_calls": total([c.result.model_calls for c in cases], "calls"),
        "tool_calls": total([len(c.result.tool_calls) for c in cases], "calls"),
        "estimated_cost_usd": total([c.estimated_cost_usd for c in cases], "USD (estimate)"),
    }
    if judged:
        metrics["judge_pass_rate"] = _rate([bool(j.passed) for j in good], missing=len(judged) - len(good))
        metrics["judge_mean_score"] = _rate(
            [j.mean_score or 0.0 for j in good], "score 1-5", missing=len(judged) - len(good)
        )
    return metrics


def run_evaluation(
    config: AgentConfig,
    dataset: Dataset,
    *,
    budget: Budget,
    split: Split = "dev",
    allow_heldout: bool = False,
    repeats: int = 1,
    evaluators: Sequence[str] | None = None,
    judge: Judge | None = None,
    agent: Agent | None = None,
    run_id: str | None = None,
    limit: int | None = None,
    progress: Callable[[int, int, str], None] | None = None,
) -> RunRecord:
    """Run every selected case, then evaluate it. Judging happens after all agent calls."""
    if split == "heldout" and not allow_heldout:
        raise HeldoutError("held-out cases are reserved for release evaluation; pass --allow-heldout to use them")
    if not 1 <= repeats <= 50:
        raise ValueError("repeats must be between 1 and 50")
    leaked = check_prompt_leakage(dataset, config.prompt.text)
    if leaked:
        raise DatasetError(f"the prompt contains text from reserved cases: {leaked}")
    cases: list[Case] = dataset.select(config.suite, split)[:limit]
    if not cases:
        raise DatasetError(f"no {split} cases for suite {config.suite}")
    budget.authorize(config.model)
    if judge:
        budget.authorize(judge.config.model)

    run_id = run_id or f"run-{datetime.now(UTC):%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
    runner = agent or Agent(config, documents=dataset.documents, schemas=dataset.schemas)
    created = datetime.now(UTC).isoformat(timespec="seconds")
    if config.is_fixture:
        # Warm up imports and caches so the first timed case is not an outlier.
        runner_warmup(runner, cases[0])
    results: list[CaseResult] = []
    total = len(cases) * repeats
    for repeat in range(repeats):
        for case in cases:
            with otel.span(
                f"evaluation_case {case.id}",
                attributes={sc.KIND: "case", sc.RUN_ID: run_id, sc.CASE_ID: case.id},
            ) as root:
                result = runner.run(case.input, correlation_id=run_id)
                with otel.span("evaluate deterministic", attributes={sc.KIND: "evaluation"}) as span:
                    checks = evaluate_case(EvaluationContext(case, result, dataset.schemas), evaluators)
                    for check in checks:
                        otel.record_evaluation(
                            check.evaluator,
                            check.score,
                            label="pass" if check.passed else "fail",
                            explanation=check.explanation,
                            target=span,
                        )
                if result.error:
                    otel.mark_error(root, result.error, result.error.partition(":")[0])
            cost = budget.prices.estimate(
                config.model.provider, config.model.id, result.input_tokens, result.output_tokens
            )
            budget.charge(cost, paid=budget.is_paid(config.model))
            results.append(
                CaseResult(
                    case_id=case.id,
                    repeat=repeat,
                    input=case.input,
                    tags=case.tags,
                    result=result,
                    evaluations=checks,
                    estimated_cost_usd=cost,
                )
            )
            if progress:
                progress(len(results), total, case.id)
    if judge:
        judge_cases(results, judge, budget, progress)
    otel.flush()
    return RunRecord(
        run_id=run_id,
        created_at=created,
        agent={
            "name": config.name,
            "version": config.version,
            "description": config.description,
            "hash": config.hash,
            "components": config.component_hashes(),
            "config": config.behaviour(),
            "model_digest": next((c.result.model_digest for c in results if c.result.model_digest), None),
        },
        dataset={
            "name": dataset.name,
            "version": dataset.version,
            "hash": dataset.hash,
            "suite": config.suite,
            "split": split,
            "case_ids": [c.id for c in cases],
        },
        evaluators={
            "hash": evaluator_set_hash(evaluators),
            "selected": list(evaluators) if evaluators else "all",
        },
        judge=judge.config.model_dump(mode="json") | {"hash": judge.config.hash} if judge else None,
        execution_kind=config.execution_kind,
        environment=environment(),
        repeats=repeats,
        budget=budget.describe(),
        cases=results,
        metrics=compute_metrics(results),
    )


def runner_warmup(agent: Agent, case: Case) -> None:
    with otel.span("warmup", attributes={sc.KIND: "warmup"}):
        agent.run(case.input)


def judge_cases(
    results: Sequence[CaseResult],
    judge: Judge,
    budget: Budget,
    progress: Callable[[int, int, str], None] | None = None,
) -> None:
    """Judge results in place. Running this last avoids swapping local models per case."""
    for index, item in enumerate(results, 1):
        item.judge = judge.evaluate(item.input, item.result.output, "\n\n".join(item.result.context))
        cost = budget.prices.estimate(
            judge.config.model.provider,
            judge.config.model.id,
            item.judge.input_tokens,
            item.judge.output_tokens,
        )
        budget.charge(cost, paid=budget.is_paid(judge.config.model))
        if progress:
            progress(index, len(results), f"judge {item.case_id}")
