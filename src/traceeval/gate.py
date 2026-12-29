"""Quality gates that turn evaluation evidence into a CI decision."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import IntEnum
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from traceeval.agents.config import ConfigError
from traceeval.regression import (
    DEFAULT_TOLERANCES,
    Comparison,
    MetricComparison,
    Outcome,
    Tolerance,
    compare_runs,
)
from traceeval.runner import RunRecord, compute_metrics
from traceeval.versions import content_hash


class ExitCode(IntEnum):
    PASSED = 0
    FAILED = 1
    USAGE = 2
    MISSING_EVIDENCE = 3
    INVALID_COMPARISON = 4


class Criterion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    metric: str
    type: Literal["min", "max", "max_regression"]
    value: float = Field(ge=0)
    required: bool = True

    @property
    def id(self) -> str:
        return f"{self.metric}:{self.type}"


class GateConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    version: str
    description: str = ""
    minimum_cases: int = Field(default=8, ge=1)
    # Applies when a drop exceeds the limit but the interval still includes no change.
    on_insufficient: Literal["fail", "warn"] = "fail"
    criteria: list[Criterion] = Field(min_length=1)

    @model_validator(mode="after")
    def _known(self) -> GateConfig:
        ids = [c.id for c in self.criteria]
        if len(ids) != len(set(ids)):
            raise ValueError("criteria must be unique")
        for item in self.criteria:
            if item.type == "max_regression" and item.metric not in DEFAULT_TOLERANCES:
                raise ValueError(f"max_regression is not supported for {item.metric}")
        if not any(c.required for c in self.criteria):
            raise ValueError("at least one criterion must be required")
        return self

    @property
    def needs_baseline(self) -> bool:
        return any(c.type == "max_regression" for c in self.criteria)

    @property
    def hash(self) -> str:
        return content_hash(self.model_dump(mode="json", exclude={"description"}))


class CriterionResult(BaseModel):
    id: str
    metric: str
    type: str
    limit: float
    actual: float | None
    required: bool
    status: Literal["pass", "fail", "warn", "missing"]
    explanation: str


class GateDecision(BaseModel):
    gate_id: str
    created_at: str
    gate: dict[str, Any]
    passed: bool
    exit_code: int
    candidate: dict[str, Any]
    baseline: dict[str, Any] | None = None
    criteria: list[CriterionResult]
    comparison: Comparison | None = None
    summary: str
    source: str = "local"


def load_gate_config(path: str | Path) -> GateConfig:
    try:
        return GateConfig.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))
    except (OSError, yaml.YAMLError) as error:
        raise ConfigError(f"cannot read gate config {path}: {type(error).__name__}") from error
    except ValidationError as error:
        first = error.errors()[0]
        raise ConfigError(f"{path}: {'.'.join(map(str, first['loc']))}: {first['msg']}") from error


def _absolute(item: Criterion, run: RunRecord, minimum_cases: int) -> CriterionResult:
    # Recomputed from case results, so an edited summary cannot change the decision.
    metric = compute_metrics(run.cases).get(item.metric)
    base: dict[str, Any] = {
        "id": item.id,
        "metric": item.metric,
        "type": item.type,
        "limit": item.value,
        "required": item.required,
    }
    if metric is None or metric.value is None:
        return CriterionResult(**base, actual=None, status="missing", explanation="The run has no such measurement.")
    cases = len({c.case_id for c in run.cases})
    if cases < minimum_cases:
        return CriterionResult(
            **base,
            actual=metric.value,
            status="missing",
            explanation=f"Only {cases} cases; the gate needs {minimum_cases}.",
        )
    good = metric.value >= item.value if item.type == "min" else metric.value <= item.value
    word = "at least" if item.type == "min" else "at most"
    return CriterionResult(
        **base,
        actual=metric.value,
        status="pass" if good else ("fail" if item.required else "warn"),
        explanation=f"Measured {metric.value:.4g}; needs {word} {item.value:g}.",
    )


def _relative(item: Criterion, found: MetricComparison | None, config: GateConfig) -> CriterionResult:
    base: dict[str, Any] = {
        "id": item.id,
        "metric": item.metric,
        "type": item.type,
        "limit": item.value,
        "required": item.required,
    }
    if found is None or found.worsening is None:
        reason = found.explanation if found else "The comparison has no such measurement."
        return CriterionResult(**base, actual=None, status="missing", explanation=reason)
    status: Literal["pass", "fail", "warn", "missing"] = "pass"
    if found.pairs < config.minimum_cases or (found.interval is None and found.worsening != 0):
        status = "missing"
    elif found.outcome is Outcome.REGRESSION:
        status = "fail" if item.required else "warn"
    elif found.outcome is Outcome.INSUFFICIENT:
        status = "fail" if item.required and config.on_insufficient == "fail" else "warn"
    elif found.outcome is Outcome.WARNING:
        status = "warn"
    return CriterionResult(**base, actual=found.worsening, status=status, explanation=found.explanation)


def evaluate_gate(
    config: GateConfig, candidate: RunRecord, baseline: RunRecord | None = None, *, source: str = "local"
) -> GateDecision:
    """Decide whether the candidate passes. Missing required evidence never passes."""
    comparison: Comparison | None = None
    if baseline is not None:
        tolerances = {
            c.metric: Tolerance(
                warn=min(DEFAULT_TOLERANCES[c.metric].warn, c.value),
                fail=c.value,
                relative=DEFAULT_TOLERANCES[c.metric].relative,
                floor=DEFAULT_TOLERANCES[c.metric].floor,
            )
            for c in config.criteria
            if c.type == "max_regression"
        }
        comparison = compare_runs(baseline, candidate, tolerances=tolerances, minimum_cases=config.minimum_cases)
    found = {m.metric: m for m in comparison.metrics} if comparison else {}
    results = [
        _relative(c, found.get(c.metric), config)
        if c.type == "max_regression"
        else _absolute(c, candidate, config.minimum_cases)
        for c in config.criteria
    ]
    required = [r for r in results if r.required]
    failed = [r for r in required if r.status == "fail"]
    missing = [r for r in required if r.status == "missing"]
    if comparison is not None and not comparison.valid:
        code = ExitCode.INVALID_COMPARISON
        summary = "Invalid comparison: " + "; ".join(comparison.invalid_reasons) + "."
    elif failed:
        code = ExitCode.FAILED
        summary = f"{len(failed)} of {len(required)} required criteria failed."
    elif missing or candidate.status != "completed":
        code = ExitCode.MISSING_EVIDENCE
        summary = f"{len(missing)} of {len(required)} required criteria have no valid evidence."
    else:
        code = ExitCode.PASSED
        summary = f"All {len(required)} required criteria passed."
    now = datetime.now(UTC).isoformat(timespec="seconds")
    return GateDecision(
        gate_id="gate-" + content_hash([config.hash, candidate.run_id, baseline.run_id if baseline else None, now], 12),
        created_at=now,
        gate={"name": config.name, "version": config.version, "hash": config.hash},
        passed=code is ExitCode.PASSED,
        exit_code=int(code),
        candidate={
            "run_id": candidate.run_id,
            "agent": candidate.agent["name"],
            "version": candidate.agent["version"],
        },
        baseline={
            "run_id": baseline.run_id,
            "agent": baseline.agent["name"],
            "version": baseline.agent["version"],
        }
        if baseline
        else None,
        criteria=results,
        comparison=comparison,
        summary=summary,
        source=source,
    )
