"""Markdown rendering for terminals, CI summaries and saved reports."""

from __future__ import annotations

from traceeval.gate import GateDecision
from traceeval.regression import Comparison
from traceeval.runner import Metric, RunRecord

_ICON = {"pass": "✅ pass", "fail": "❌ fail", "warn": "⚠️ warn", "missing": "❔ missing"}


def format_metric(metric: Metric) -> str:
    if metric.value is None:
        return "not available"
    if metric.unit == "ratio":
        return f"{metric.value:.1%}"
    if metric.unit == "ms":
        return f"{metric.value:,.1f} ms"
    if metric.unit in {"tokens", "calls"}:
        return f"{metric.value:,.0f}"
    return f"{metric.value:.3f} {metric.unit}"


def _cell(text: object) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _kind(kind: str) -> str:
    return "deterministic fixture, not a language model" if kind == "deterministic_fixture" else "language model"


def run_markdown(run: RunRecord) -> str:
    lines = [
        f"# Evaluation run `{run.run_id}`",
        "",
        f"- Agent: **{run.agent['name']} {run.agent['version']}** (`{run.agent['hash']}`)",
        f"- Model: `{run.agent['config']['model']['id']}` ({_kind(run.execution_kind)})",
        f"- Dataset: {run.dataset['name']} {run.dataset['version']}, {run.dataset['suite']}/{run.dataset['split']},"
        f" {len(run.dataset['case_ids'])} cases × {run.repeats} (`{run.dataset['hash']}`)",
        f"- Created: {run.created_at}",
        "",
        "| Metric | Value | Samples | Missing |",
        "|---|---:|---:|---:|",
    ]
    lines += [
        f"| {name} | {format_metric(m)} | {m.samples} | {m.missing} |"
        for name, m in run.metrics.items()
        if m.samples or m.missing
    ]
    failures = [c for c in run.cases if not c.success]
    lines += ["", f"## Failed cases ({len(failures)})", ""]
    if failures:
        lines += ["| Case | Failed checks | Reason |", "|---|---|---|"]
        for case in failures:
            checks = [e for e in case.evaluations if not e.passed]
            reason = case.result.error or "; ".join(e.explanation for e in checks)
            lines.append(f"| {case.case_id} | {', '.join(e.evaluator for e in checks)} | {_cell(reason)} |")
    else:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def comparison_markdown(item: Comparison) -> str:
    lines = [
        f"# {item.baseline['agent']} {item.baseline['version']} → {item.candidate['version']}",
        "",
        f"**Result: {item.overall.value.replace('_', ' ')}**",
        "",
    ]
    lines += [f"- Not comparable: {r}" for r in item.invalid_reasons] + [f"- Note: {n}" for n in item.notes]
    if item.metrics:
        lines += [
            "",
            "Positive change means the candidate is worse. Intervals are 95% paired bootstrap intervals.",
            "",
            "| Metric | Baseline | Candidate | Change | 95% interval | Outcome |",
            "|---|---:|---:|---:|---:|---|",
        ]
        for m in item.metrics:

            def show(value: float | None, percent: bool = m.relative) -> str:
                return "–" if value is None else (f"{value:+.1%}" if percent else f"{value:+.3f}")

            interval = f"{show(m.interval[0])} to {show(m.interval[1])}" if m.interval else "–"
            values = ["–" if v is None else f"{v:,.3f}" for v in (m.baseline, m.candidate)]
            lines.append(
                f"| {m.metric} | {values[0]} | {values[1]} | {show(m.worsening)} | {interval}"
                f" | {m.outcome.value.replace('_', ' ')} |"
            )
    if item.success_test:
        test = item.success_test
        p_value = "< 0.0001" if test["p_value"] < 0.0001 else f"= {test['p_value']:.4f}"
        lines += ["", f"Exact McNemar test: {test['lost']} cases lost, {test['gained']} gained, p {p_value}."]
    if item.config_changes:
        lines += ["", "## Configuration changes", "", "| Setting | Baseline | Candidate |", "|---|---|---|"]
        lines += [f"| `{c['path']}` | {_cell(c['baseline'])} | {_cell(c['candidate'])} |" for c in item.config_changes]
    if item.regressed_cases:
        lines += ["", "## Cases that got worse", ""]
        lines += [f"- `{c.case_id}`: {', '.join(c.failed_checks) or 'agent error'}" for c in item.regressed_cases]
    return "\n".join(lines) + "\n"


def gate_markdown(decision: GateDecision) -> str:
    state = "PASSED" if decision.passed else "FAILED"
    versions = (
        f"{decision.baseline['version']} → {decision.candidate['version']}"
        if decision.baseline
        else decision.candidate["version"]
    )
    lines = [
        f"## TraceEval quality gate: {state}",
        "",
        f"`{decision.gate['name']}` {decision.gate['version']} · {decision.candidate['agent']} {versions}"
        f" · exit code {decision.exit_code}",
        "",
        decision.summary,
        "",
        "| Criterion | Limit | Measured | Required | Status | Detail |",
        "|---|---:|---:|---|---|---|",
    ]
    for c in decision.criteria:
        actual = "–" if c.actual is None else f"{c.actual:.4g}"
        lines.append(
            f"| {c.metric} ({c.type.replace('_', ' ')}) | {c.limit:g} | {actual} | {'yes' if c.required else 'no'}"
            f" | {_ICON[c.status]} | {_cell(c.explanation)} |"
        )
    if decision.comparison and decision.comparison.regressed_cases:
        names = ", ".join(f"`{c.case_id}`" for c in decision.comparison.regressed_cases)
        lines += ["", f"Cases that got worse: {names}"]
    return "\n".join(lines) + "\n"
