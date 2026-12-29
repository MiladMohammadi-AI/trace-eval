"""Paired comparison of a baseline run and a candidate run."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from traceeval.runner import CaseResult, RunRecord
from traceeval.stats import mcnemar_exact, paired_mean_ci, paired_quantile_ci
from traceeval.versions import content_hash, diff_configs


class Outcome(StrEnum):
    IMPROVEMENT = "improvement"
    ACCEPTABLE = "acceptable_variation"
    WARNING = "warning"
    REGRESSION = "regression"
    INSUFFICIENT = "insufficient_evidence"
    INVALID = "invalid_comparison"


class Tolerance(BaseModel):
    """How much worse a metric may get. ``relative`` tolerances are fractions of the baseline."""

    model_config = ConfigDict(extra="forbid")
    warn: float = Field(ge=0)
    fail: float = Field(ge=0)
    relative: bool = False
    # Smaller absolute changes are noise, whatever their relative size.
    floor: float = Field(default=0, ge=0)


DEFAULT_TOLERANCES: dict[str, Tolerance] = {
    "task_success_rate": Tolerance(warn=0.02, fail=0.05),
    "mean_score": Tolerance(warn=0.02, fail=0.05),
    "tool_selection_accuracy": Tolerance(warn=0.02, fail=0.05),
    "structured_output_validity": Tolerance(warn=0.01, fail=0.03),
    "citation_accuracy": Tolerance(warn=0.02, fail=0.05),
    "error_rate": Tolerance(warn=0.01, fail=0.03),
    "latency_p50_ms": Tolerance(warn=0.15, fail=0.30, relative=True, floor=10),
    "latency_p95_ms": Tolerance(warn=0.20, fail=0.40, relative=True, floor=10),
    "model_compute_p50_ms": Tolerance(warn=0.15, fail=0.30, relative=True, floor=10),
    "input_tokens": Tolerance(warn=0.10, fail=0.25, relative=True),
    "output_tokens": Tolerance(warn=0.10, fail=0.25, relative=True),
    "estimated_cost_usd": Tolerance(warn=0.10, fail=0.25, relative=True),
}
MINIMUM_CASES = 8
# Above this ratio of wall time to model compute, a run mostly measured waiting.
MAX_WAIT_RATIO = 3.0


class MetricComparison(BaseModel):
    metric: str
    outcome: Outcome
    baseline: float | None = None
    candidate: float | None = None
    # Positive always means the candidate is worse.
    worsening: float | None = None
    interval: tuple[float, float] | None = None
    relative: bool = False
    pairs: int = 0
    explanation: str


class CaseChange(BaseModel):
    case_id: str
    baseline_success: float
    candidate_success: float
    failed_checks: list[str] = Field(default_factory=list)


class Comparison(BaseModel):
    comparison_id: str
    created_at: str
    baseline: dict[str, Any]
    candidate: dict[str, Any]
    valid: bool
    invalid_reasons: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    overall: Outcome
    metrics: list[MetricComparison]
    success_test: dict[str, float | int] | None = None
    config_changes: list[dict[str, Any]] = Field(default_factory=list)
    regressed_cases: list[CaseChange] = Field(default_factory=list)
    improved_cases: list[CaseChange] = Field(default_factory=list)


def _identity(run: RunRecord) -> dict[str, Any]:
    return {
        "run_id": run.run_id,
        "agent": run.agent["name"],
        "version": run.agent["version"],
        "hash": run.agent["hash"],
        "suite": run.dataset["suite"],
        "split": run.dataset["split"],
        "dataset_version": run.dataset["version"],
        "execution_kind": run.execution_kind,
    }


def validity_problems(baseline: RunRecord, candidate: RunRecord) -> list[str]:
    checks = (
        (baseline.dataset["hash"] != candidate.dataset["hash"], "the dataset content differs"),
        (baseline.dataset["suite"] != candidate.dataset["suite"], "the evaluation suite differs"),
        (baseline.dataset["split"] != candidate.dataset["split"], "the dataset split differs"),
        (
            sorted(baseline.dataset["case_ids"]) != sorted(candidate.dataset["case_ids"]),
            "the runs cover different cases",
        ),
        (baseline.evaluators["hash"] != candidate.evaluators["hash"], "the evaluators differ"),
        (
            baseline.execution_kind != candidate.execution_kind,
            "one run used a deterministic fixture and the other a real model",
        ),
        (baseline.status != "completed" or candidate.status != "completed", "a run did not complete"),
        (not baseline.cases or not candidate.cases, "a run has no results"),
    )
    return [reason for failed, reason in checks if failed]


def _group(run: RunRecord) -> dict[str, list[CaseResult]]:
    grouped: dict[str, list[CaseResult]] = defaultdict(list)
    for item in run.cases:
        grouped[item.case_id].append(item)
    return grouped


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values)


def _check(evaluator: str) -> Callable[[CaseResult], float | None]:
    def read(item: CaseResult) -> float | None:
        return next((float(e.passed) for e in item.evaluations if e.evaluator == evaluator), None)

    return read


def _structured(item: CaseResult) -> float | None:
    checks = [e.passed for e in item.evaluations if e.evaluator in {"json_valid", "json_schema"}]
    return float(all(checks)) if checks else None


# metric: (value for one case, whether higher is better)
_RATES: dict[str, tuple[Callable[[CaseResult], float | None], bool]] = {
    "task_success_rate": (lambda c: float(c.success), True),
    "mean_score": (lambda c: c.score, True),
    "tool_selection_accuracy": (_check("tool_selection"), True),
    "structured_output_validity": (_structured, True),
    "citation_accuracy": (_check("citations"), True),
    "error_rate": (lambda c: float(c.result.error is not None), False),
}
_LATENCY = {"latency_p50_ms": 0.5, "latency_p95_ms": 0.95}


def _waiting_dominates(run: RunRecord) -> bool:
    """True when a shared model server spent most of the time queueing or loading."""
    done = [c.result for c in run.cases if c.result.error is None and c.result.model_compute_ms]
    wall = sum(r.latency_ms for r in done)
    return bool(done) and wall > MAX_WAIT_RATIO * sum(r.model_compute_ms or 0 for r in done)


_USAGE: dict[str, Callable[[CaseResult], float | None]] = {
    "input_tokens": lambda c: c.result.input_tokens,
    "output_tokens": lambda c: c.result.output_tokens,
    "estimated_cost_usd": lambda c: c.estimated_cost_usd,
}


def classify(
    worsening: float, interval: tuple[float, float] | None, tolerance: Tolerance, pairs: int, minimum: int
) -> tuple[Outcome, str]:
    """Combine effect size with uncertainty.

    A regression needs both a change beyond the limit and an interval that excludes
    zero. A large change without that support is insufficient evidence, not a pass.
    """
    if pairs < minimum:
        return Outcome.INSUFFICIENT, f"Only {pairs} paired cases; at least {minimum} are needed."
    if interval is None:
        return Outcome.INSUFFICIENT, "No confidence interval could be computed."
    low, high = interval
    if worsening > tolerance.fail:
        if low > 0:
            return Outcome.REGRESSION, "Worse than the limit, and the interval excludes no change."
        return Outcome.INSUFFICIENT, "Worse than the limit, but the interval includes no change."
    if worsening > tolerance.warn:
        return Outcome.WARNING, "Worse than the warning level but within the limit."
    if worsening < 0 and high < 0:
        return Outcome.IMPROVEMENT, "Better, and the interval excludes no change."
    return Outcome.ACCEPTABLE, "Within the configured tolerance."


def _pairs(
    left: dict[str, list[CaseResult]],
    right: dict[str, list[CaseResult]],
    read: Callable[[CaseResult], float | None],
) -> tuple[list[float], list[float], int]:
    """Per-case means for cases where both runs have every value."""
    first, second, missing = [], [], 0
    for case_id in sorted(left):
        a = [read(c) for c in left[case_id]]
        b = [read(c) for c in right[case_id]]
        known_a, known_b = [v for v in a if v is not None], [v for v in b if v is not None]
        if len(known_a) == len(a) and len(known_b) == len(b):
            first.append(_mean(known_a))
            second.append(_mean(known_b))
        else:
            missing += 1
    return first, second, missing


def compare_runs(
    baseline: RunRecord,
    candidate: RunRecord,
    *,
    tolerances: dict[str, Tolerance] | None = None,
    minimum_cases: int = MINIMUM_CASES,
) -> Comparison:
    limits = {**DEFAULT_TOLERANCES, **(tolerances or {})}
    problems = validity_problems(baseline, candidate)
    identity = content_hash([baseline.run_id, candidate.run_id, {k: v.model_dump() for k, v in limits.items()}], 12)
    comparison = Comparison(
        comparison_id=f"cmp-{identity}",
        created_at=datetime.now(UTC).isoformat(timespec="seconds"),
        baseline=_identity(baseline),
        candidate=_identity(candidate),
        valid=not problems,
        invalid_reasons=problems,
        overall=Outcome.INVALID,
        metrics=[],
        config_changes=diff_configs(baseline.agent["config"], candidate.agent["config"]),
    )
    if problems:
        return comparison

    left, right = _group(baseline), _group(candidate)
    for name, (read, higher_is_better) in _RATES.items():
        first, second, _ = _pairs(left, right, read)
        if not first:
            continue  # The suite has no such check.
        sign = 1 if higher_is_better else -1
        differences = [sign * (a - b) for a, b in zip(first, second, strict=True)]
        comparison.metrics.append(
            _result(
                name, _mean(first), _mean(second), _mean(differences), paired_mean_ci(differences), limits[name],
                len(first), minimum_cases,
            )
        )  # fmt: skip

    obstacle = None
    if baseline.environment["fingerprint"] != candidate.environment["fingerprint"]:
        obstacle = "The runs used different machines or software, so latency is not comparable."
    elif _waiting_dominates(baseline) or _waiting_dominates(candidate):
        obstacle = "Most of the time was spent waiting for the model server, so latency is not comparable."
    first, second, _ = _pairs(left, right, lambda c: None if c.result.error else c.result.latency_ms)
    for name, q in _LATENCY.items():
        if obstacle:
            comparison.metrics.append(
                MetricComparison(
                    metric=name,
                    outcome=Outcome.INVALID,
                    explanation=obstacle,
                )
            )
        elif first:
            a, b = _quantile(first, q), _quantile(second, q)
            interval = paired_quantile_ci(first, second, q)
            comparison.metrics.append(_result(name, a, b, b - a, interval, limits[name], len(first), minimum_cases))

    same_machine = baseline.environment["fingerprint"] == candidate.environment["fingerprint"]
    first, second, _ = _pairs(left, right, lambda c: c.result.model_compute_ms)
    if first and same_machine:
        a, b = _quantile(first, 0.5), _quantile(second, 0.5)
        name = "model_compute_p50_ms"
        interval = paired_quantile_ci(first, second, 0.5)
        comparison.metrics.append(_result(name, a, b, b - a, interval, limits[name], len(first), minimum_cases))

    for name, read in _USAGE.items():
        first, second, missing = _pairs(left, right, read)
        if missing:
            comparison.metrics.append(
                MetricComparison(
                    metric=name,
                    outcome=Outcome.INSUFFICIENT,
                    pairs=len(first),
                    explanation=f"The provider did not report this for {missing} of {len(left)} cases.",
                )
            )
        elif first:
            differences = [b - a for a, b in zip(first, second, strict=True)]
            comparison.metrics.append(
                _result(
                    name, _mean(first), _mean(second), _mean(differences), paired_mean_ci(differences), limits[name],
                    len(first), minimum_cases,
                )
            )  # fmt: skip

    _describe_cases(comparison, left, right)
    if baseline.repeats == candidate.repeats == 1 or baseline.execution_kind == "deterministic_fixture":
        comparison.success_test = mcnemar_exact(
            [all(c.success for c in left[k]) for k in sorted(left)],
            [all(c.success for c in right[k]) for k in sorted(left)],
        )
    if baseline.agent.get("model_digest") != candidate.agent.get("model_digest"):
        comparison.notes.append("The runs used different model weights.")
    if baseline.agent["hash"] == candidate.agent["hash"]:
        comparison.notes.append("Both runs use the same configuration.")
    comparison.overall = _overall(comparison.metrics)
    return comparison


def _quantile(values: Sequence[float], q: float) -> float:
    from traceeval.stats import quantile

    return quantile(values, q) or 0.0


def _result(
    name: str,
    baseline: float,
    candidate: float,
    worsening: float,
    interval: tuple[float, float] | None,
    tolerance: Tolerance,
    pairs: int,
    minimum: int,
) -> MetricComparison:
    small = False
    if tolerance.relative:
        if baseline == 0:
            # Relative change from zero is undefined: no change is fine, any increase is not.
            outcome = Outcome.ACCEPTABLE if candidate == 0 else Outcome.INSUFFICIENT
            return MetricComparison(
                metric=name, outcome=outcome, baseline=baseline, candidate=candidate, relative=True, pairs=pairs,
                worsening=0.0 if candidate == 0 else None,
                explanation="Both are zero." if candidate == 0 else "Relative change from zero is undefined.",
            )  # fmt: skip
        small = abs(worsening) < tolerance.floor
        worsening /= baseline
        interval = (interval[0] / baseline, interval[1] / baseline) if interval else None
    outcome, explanation = classify(worsening, interval, tolerance, pairs, minimum)
    if small and pairs >= minimum:
        outcome = Outcome.ACCEPTABLE
        explanation = f"The change is smaller than {tolerance.floor:g} ms, which is treated as noise."
    return MetricComparison(
        metric=name,
        outcome=outcome,
        baseline=baseline,
        candidate=candidate,
        worsening=worsening,
        interval=interval,
        relative=tolerance.relative,
        pairs=pairs,
        explanation=explanation,
    )


def _describe_cases(
    comparison: Comparison, left: dict[str, list[CaseResult]], right: dict[str, list[CaseResult]]
) -> None:
    for case_id in sorted(left):
        before = _mean([float(c.success) for c in left[case_id]])
        after = _mean([float(c.success) for c in right[case_id]])
        if before == after:
            continue
        failing = sorted({e.evaluator for c in right[case_id] for e in c.evaluations if not e.passed})
        change = CaseChange(case_id=case_id, baseline_success=before, candidate_success=after, failed_checks=failing)
        (comparison.regressed_cases if after < before else comparison.improved_cases).append(change)


def _overall(metrics: Sequence[MetricComparison]) -> Outcome:
    outcomes = {m.outcome for m in metrics if m.worsening is not None}
    quality = {m.outcome for m in metrics if m.metric in _RATES}
    for level in (Outcome.REGRESSION, Outcome.INSUFFICIENT, Outcome.WARNING):
        if level in outcomes:
            return level
    return Outcome.IMPROVEMENT if Outcome.IMPROVEMENT in quality else Outcome.ACCEPTABLE
