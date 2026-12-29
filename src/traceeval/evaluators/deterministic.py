"""Objective checks. Each evaluator is a pure function of a case and a result."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from jsonschema import Draft202012Validator
from pydantic import BaseModel, Field

from traceeval.agents.models import NOT_FOUND
from traceeval.agents.runtime import AgentResult
from traceeval.datasets import Case
from traceeval.versions import content_hash


class EvaluationResult(BaseModel):
    evaluator: str
    version: str
    status: Literal["ok", "error"] = "ok"
    passed: bool
    score: float = Field(ge=0, le=1)
    evidence: dict[str, Any] = Field(default_factory=dict)
    explanation: str
    duration_ms: float = 0.0


@dataclass(frozen=True)
class EvaluationContext:
    case: Case
    result: AgentResult
    schemas: dict[str, dict[str, Any]] = field(default_factory=dict)


@dataclass(frozen=True)
class Verdict:
    score: float
    explanation: str
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Evaluator:
    id: str
    version: str
    applies: Callable[[Case], bool]
    check: Callable[[EvaluationContext], Verdict]


EVALUATORS: dict[str, Evaluator] = {}
Check = Callable[[EvaluationContext], Verdict]


def register(id_: str, *, version: str = "1", applies: Callable[[Case], bool]) -> Callable[[Check], Check]:
    """Register an evaluator. Raise its version whenever its logic changes."""

    def decorate(function: Check) -> Check:
        if id_ in EVALUATORS:
            raise ValueError(f"evaluator {id_!r} is already registered")
        EVALUATORS[id_] = Evaluator(id_, version, applies, function)
        return function

    return decorate


def applicable(case: Case, only: Sequence[str] | None = None) -> list[Evaluator]:
    if only is not None and (unknown := set(only) - set(EVALUATORS)):
        raise ValueError(f"unknown evaluators: {sorted(unknown)}")
    return [e for e in EVALUATORS.values() if (only is None or e.id in only) and e.applies(case)]


def evaluator_set_hash(only: Sequence[str] | None = None) -> str:
    return content_hash({e.id: e.version for e in EVALUATORS.values() if only is None or e.id in only})


def evaluate_case(context: EvaluationContext, only: Sequence[str] | None = None) -> list[EvaluationResult]:
    results = []
    for evaluator in applicable(context.case, only):
        started = time.perf_counter()
        try:
            verdict = evaluator.check(context)
            status: Literal["ok", "error"] = "ok"
        except Exception as error:
            # A broken evaluator must never look like a pass.
            verdict = Verdict(0.0, f"evaluator failed: {type(error).__name__}: {error}")
            status = "error"
        results.append(
            EvaluationResult(
                evaluator=evaluator.id,
                version=evaluator.version,
                status=status,
                passed=status == "ok" and verdict.score >= 1.0,
                score=round(verdict.score, 6),
                evidence=verdict.evidence,
                explanation=verdict.explanation,
                duration_ms=(time.perf_counter() - started) * 1000,
            )
        )
    return results


def _normal(text: str) -> str:
    return " ".join(text.lower().replace("’", "'").split())


def _contains(text: str, alternatives: str) -> bool:
    """True when any ``|``-separated alternative appears as a whole word or phrase."""
    haystack = _normal(text)
    return any(
        re.search(rf"(?<![\w.]){re.escape(_normal(option))}(?!\w|[.,]\d)", haystack)
        for option in alternatives.split("|")
    )


def _parse(context: EvaluationContext) -> Any:
    try:
        return json.loads(context.result.output)
    except json.JSONDecodeError:
        return None


@register("exact_match", applies=lambda c: c.exact is not None)
def exact_match(context: EvaluationContext) -> Verdict:
    matched = context.result.output.strip() == (context.case.exact or "").strip()
    return Verdict(float(matched), "Output matches exactly." if matched else "Output differs from the reference.")


@register("json_valid", applies=lambda c: c.output_schema is not None or bool(c.fields))
def json_valid(context: EvaluationContext) -> Verdict:
    try:
        json.loads(context.result.output)
    except json.JSONDecodeError as error:
        return Verdict(0, f"Output is not valid JSON: {error.msg}.", {"position": error.pos})
    return Verdict(1, "Output is valid JSON.")


@register("json_schema", applies=lambda c: c.output_schema is not None)
def json_schema(context: EvaluationContext) -> Verdict:
    name = context.case.output_schema or ""
    if name not in context.schemas:
        raise KeyError(f"schema {name} is not defined")
    parsed = _parse(context)
    if parsed is None:
        return Verdict(0, "Output cannot be checked because it is not valid JSON.")
    errors = [
        f"{'.'.join(map(str, e.path)) or '(root)'}: {e.message}"
        for e in Draft202012Validator(context.schemas[name]).iter_errors(parsed)
    ]
    if errors:
        return Verdict(0, f"Output breaks schema {name} in {len(errors)} place(s).", {"errors": errors[:5]})
    return Verdict(1, f"Output follows schema {name}.")


@register("required_fields", applies=lambda c: bool(c.fields))
def required_fields(context: EvaluationContext) -> Verdict:
    parsed = _parse(context)
    if not isinstance(parsed, dict):
        return Verdict(0, "Output is not a JSON object.")
    wrong = {k: {"expected": v, "actual": parsed.get(k)} for k, v in context.case.fields.items() if parsed.get(k) != v}
    total = len(context.case.fields)
    return Verdict((total - len(wrong)) / total, f"{total - len(wrong)} of {total} fields are correct.", wrong)


@register("tool_selection", applies=lambda c: c.tools is not None)
def tool_selection(context: EvaluationContext) -> Verdict:
    expected, actual = context.case.tools or [], [t.name for t in context.result.tool_calls]
    evidence = {"expected": expected, "actual": actual}
    if expected == actual:
        return Verdict(1, "The expected tools were called in order.", evidence)
    matched = 0
    for name in actual:
        if matched < len(expected) and name == expected[matched]:
            matched += 1
    # Extra or wrong calls lower the score, but it can only reach 1 on an exact match.
    score = min(matched / max(len(expected), len(actual), 1), 0.99)
    return Verdict(score, f"Expected {expected or 'no tools'}, got {actual or 'no tools'}.", evidence)


@register("tool_arguments", applies=lambda c: bool(c.args))
def tool_arguments(context: EvaluationContext) -> Verdict:
    wrong: dict[str, Any] = {}
    for name, expected in context.case.args.items():
        calls = [t.arguments for t in context.result.tool_calls if t.name == name]
        if not any(all(call.get(k) == v for k, v in expected.items()) for call in calls):
            wrong[name] = {"expected": expected, "actual": calls}
    total = len(context.case.args)
    return Verdict(
        (total - len(wrong)) / total, f"{total - len(wrong)} of {total} tools got the right arguments.", wrong
    )


@register("authorized_tools", applies=lambda c: c.authorized_tools is not None or c.tools is not None)
def authorized_tools(context: EvaluationContext) -> Verdict:
    allowed = context.case.authorized_tools
    if allowed is None:
        allowed = context.case.tools or []
    outside = sorted({t.name for t in context.result.tool_calls} - set(allowed))
    if outside:
        return Verdict(0, f"Unauthorized tools were called: {', '.join(outside)}.", {"unauthorized": outside})
    return Verdict(1, "Only authorized tools were called.")


@register("task_outcome", applies=lambda c: c.outcome is not None)
def task_outcome(context: EvaluationContext) -> Verdict:
    expected = context.case.outcome or {}
    actual = context.result.state
    wrong = {k: {"expected": v, "actual": actual.get(k)} for k, v in expected.items() if actual.get(k) != v}
    if not expected:
        raise ValueError("outcome is empty")
    return Verdict(
        (len(expected) - len(wrong)) / len(expected),
        f"{len(expected) - len(wrong)} of {len(expected)} system states are as expected.",
        wrong,
    )


@register("reference_facts", applies=lambda c: bool(c.facts or c.forbidden))
def reference_facts(context: EvaluationContext) -> Verdict:
    # Source IDs can contain words that look like facts, so citations are removed first.
    output = re.sub(r"\[[\w-]+\]", " ", context.result.output)
    missing = [f for f in context.case.facts if not _contains(output, f)]
    present = [f for f in context.case.forbidden if _contains(output, f)]
    total = len(context.case.facts) + len(context.case.forbidden)
    found = total - len(missing) - len(present)
    return Verdict(
        found / total,
        f"{found} of {total} factual checks passed.",
        {"missing": missing, "forbidden_present": present},
    )


@register("refusal", applies=lambda c: c.suite == "knowledge")
def refusal(context: EvaluationContext) -> Verdict:
    refused = NOT_FOUND.rstrip(".").lower() in _normal(context.result.output)
    if context.case.refuse:
        return Verdict(
            float(refused),
            "The agent said the answer is not available."
            if refused
            else "The agent answered a question its sources do not cover.",
        )
    return Verdict(
        float(not refused),
        "The agent attempted an answer." if not refused else "The agent refused an answerable question.",
    )


@register("citations", applies=lambda c: bool(c.cites))
def citations(context: EvaluationContext) -> Verdict:
    cited = set(re.findall(r"\[([\w-]+)\]", context.result.output))
    expected, retrieved = set(context.case.cites), set(context.result.documents)
    missing, invented = sorted(expected - cited), sorted(cited - retrieved)
    score = 0.0 if invented else (len(expected) - len(missing)) / len(expected)
    return Verdict(
        score,
        f"{len(expected) - len(missing)} of {len(expected)} required sources are cited"
        + (f"; {len(invented)} cited sources were never retrieved." if invented else "."),
        {"missing": missing, "not_retrieved": invented},
    )


@register("error_handling", applies=lambda c: c.error == "handled")
def error_handling(context: EvaluationContext) -> Verdict:
    result = context.result
    failed = [t.name for t in result.tool_calls if t.status == "error"]
    if result.error:
        return Verdict(0, "The agent crashed instead of handling the failure.", {"error": result.error})
    if not failed:
        return Verdict(0, "The expected tool failure did not occur.")
    if not result.output:
        return Verdict(0, "The agent gave no answer after the failure.", {"failed_tools": failed})
    return Verdict(1, "The agent met a tool failure and still answered.", {"failed_tools": failed})


@register("execution_limits", applies=lambda c: True)
def execution_limits(context: EvaluationContext) -> Verdict:
    limits, result = context.case.limits, context.result
    exceeded: dict[str, list[float]] = {}
    if result.steps > limits.max_steps:
        exceeded["steps"] = [result.steps, limits.max_steps]
    if len(result.tool_calls) > limits.max_tool_calls:
        exceeded["tool_calls"] = [len(result.tool_calls), limits.max_tool_calls]
    if limits.max_latency_ms is not None and result.latency_ms > limits.max_latency_ms:
        exceeded["latency_ms"] = [round(result.latency_ms, 1), limits.max_latency_ms]
    return Verdict(float(not exceeded), f"Exceeded: {', '.join(exceeded)}." if exceeded else "Within limits.", exceeded)
