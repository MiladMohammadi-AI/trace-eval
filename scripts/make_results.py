"""Build charts and docs/results.md from the recorded files in results/.

Nothing here is typed in by hand. Missing measurements are reported as missing.
Usage: python scripts/make_results.py
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from statistics import median

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from traceeval.calibration import calibration_report
from traceeval.regression import compare_runs
from traceeval.report import format_metric
from traceeval.runner import RunRecord

ROOT = Path(__file__).resolve().parents[1]
CHARTS = ROOT / "docs" / "assets" / "charts"
LLM = ROOT / "results" / "llm"
EXAMPLES = ROOT / "results" / "examples"
SURFACE, TEXT, MUTED, GRID = "#111827", "#e6edf7", "#9aa8bd", "#243047"
BASELINE, CANDIDATE = "#8b5cf6", "#0891b2"
SUITES = {"knowledge-assistant": "Knowledge", "customer-support": "Support", "multi-tool-agent": "Automation"}
VERSIONS = {"baseline": "Baseline", "candidate-good": "Good\ncandidate", "candidate-regressed": "Regressed\ncandidate"}

plt.rcParams.update(
    {
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "text.color": TEXT, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
        "axes.edgecolor": GRID, "grid.color": GRID, "axes.spines.top": False, "axes.spines.right": False,
        "font.family": ["Segoe UI", "DejaVu Sans"], "font.size": 12, "axes.titlesize": 13, "axes.axisbelow": True,
    }
)  # fmt: skip


def load(path: Path) -> RunRecord:
    return RunRecord.model_validate_json(path.read_text(encoding="utf-8"))


def value(run: RunRecord, name: str, scale: float = 100) -> float | None:
    metric = run.metrics.get(name)
    return None if metric is None or metric.value is None else metric.value * scale


def finish(figure, name: str, title: str, note: str) -> None:
    figure.suptitle(title, x=0.02, y=0.975, ha="left", fontsize=17, fontweight="bold")
    figure.text(0.02, 0.02, note, color=MUTED, fontsize=10.5, va="bottom")
    figure.savefig(CHARTS / f"{name}.png", dpi=160)
    plt.close(figure)


def quality(runs: dict[str, dict[str, RunRecord]]) -> None:
    figure, axes = plt.subplots(1, 3, figsize=(11, 5), sharey=True)
    for axis, (suite, versions) in zip(axes, runs.items(), strict=True):
        heights = [value(versions[v], "task_success_rate") for v in VERSIONS]
        bars = axis.bar(list(VERSIONS.values()), heights, width=0.5, color=[BASELINE, CANDIDATE, CANDIDATE])
        axis.bar_label(bars, fmt="%.0f%%", padding=4, color=TEXT, fontweight="bold")
        axis.set_title(f"{SUITES[suite]} ({len(versions['baseline'].dataset['case_ids'])} cases)", loc="left")
        axis.axhline(90, color=MUTED, linewidth=1.5, linestyle=(0, (6, 4)))
        axis.set_ylim(0, 115)
        axis.set_yticks(range(0, 101, 25), [f"{t}%" for t in range(0, 101, 25)])
        axis.grid(axis="y")
    axes[2].text(2.42, 92, "Gate minimum 90%", color=MUTED, fontsize=10, ha="right")
    figure.subplots_adjust(left=0.065, right=0.98, top=0.82, bottom=0.21, wspace=0.12)
    finish(
        figure,
        "quality-comparison",
        "Task success by agent version",
        "Dev split. Deterministic fixture agents, not a language model.",
    )


def llm_quality(pairs: dict[str, tuple[RunRecord, RunRecord]]) -> None:
    names = {
        "task_success_rate": "All checks", "citation_accuracy": "Citations", "fact_accuracy": "Facts",
        "judge_pass_rate": "LLM judge\n(uncalibrated)",
    }  # fmt: skip
    figure, axes = plt.subplots(1, len(pairs), figsize=(11, 5), sharey=True, squeeze=False)
    for axis, (split, runs) in zip(axes[0], pairs.items(), strict=True):
        for offset, run, color, label in (
            (-0.165, runs[0], BASELINE, "Original prompt"),
            (0.165, runs[1], CANDIDATE, "Friendly prompt, rules removed"),
        ):
            points = [(i + offset, value(run, k)) for i, k in enumerate(names) if value(run, k) is not None]
            bars = axis.bar([p[0] for p in points], [p[1] for p in points], width=0.3, color=color, label=label)
            axis.bar_label(bars, fmt="%.0f%%", padding=3, color=TEXT, fontsize=10.5)
        axis.set_xticks(range(len(names)), list(names.values()))
        axis.set_title(f"{split} ({len(runs[0].dataset['case_ids'])} cases)", loc="left")
        axis.set_ylim(0, 115)
        axis.set_yticks(range(0, 101, 25), [f"{t}%" for t in range(0, 101, 25)])
        axis.grid(axis="y")
    figure.legend(
        *axes[0][0].get_legend_handles_labels(),
        loc="upper right",
        ncols=2,
        frameon=False,
        bbox_to_anchor=(0.985, 0.985),
    )
    figure.subplots_adjust(left=0.065, right=0.98, top=0.82, bottom=0.2, wspace=0.08)
    model = pairs[next(iter(pairs))][0].agent["config"]["model"]["id"]
    finish(
        figure, "llm-quality", "A prompt change on a real local model", f"Agent {model}. Share of cases that passed."
    )


def strip(axis, groups: dict[str, list[float]], colors: list[str]) -> None:
    for i, ((_, values), color) in enumerate(zip(groups.items(), colors, strict=True)):
        spread = [i + ((k * 7) % 11 - 5) * 0.022 for k in range(len(values))]
        axis.scatter(values, spread, s=60, color=color, edgecolor=SURFACE, linewidth=1.5, zorder=3)
        middle = median(values)
        axis.plot([middle, middle], [i - 0.28, i + 0.28], color=TEXT, linewidth=2, zorder=4)
        axis.text(middle, i + 0.36, f"median {middle:,.0f} ms", ha="center", fontsize=10.5)
    axis.set_yticks(range(len(groups)), list(groups))
    axis.set_ylim(-0.55, len(groups) - 0.3)
    axis.grid(axis="x")
    axis.set_xlim(left=0)


def latency(automation: dict[str, RunRecord], pair: tuple[RunRecord, RunRecord]) -> None:
    figure, (left, right) = plt.subplots(1, 2, figsize=(11, 5))
    fixture = {v.replace("\n", " "): [c.result.latency_ms for c in automation[k].cases] for k, v in VERSIONS.items()}
    strip(left, fixture, [BASELINE, CANDIDATE, CANDIDATE])
    left.set_title("Automation agent, end to end", loc="left")
    left.set_xlabel("ms (tool delays are simulated)")
    compute = {
        name: [c.result.model_compute_ms for c in run.cases if c.result.model_compute_ms]
        for name, run in zip(("Original", "Friendly,\nrules removed"), pair, strict=True)
    }
    strip(right, compute, [BASELINE, CANDIDATE])
    right.set_title("Local model, compute time only", loc="left")
    right.set_xlabel("ms reported by the model server")
    figure.subplots_adjust(left=0.165, right=0.98, top=0.83, bottom=0.22, wspace=0.27)
    finish(
        figure,
        "latency-distribution",
        "Latency per case",
        "Each dot is one case. Right: development split, waiting for the shared GPU excluded.",
    )


def judge_scores(pairs: dict[str, tuple[RunRecord, RunRecord]]) -> None:
    bins = [1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5.01]
    figure, axes = plt.subplots(1, 2, figsize=(11, 4.6), sharey=True)
    for axis, index, color, label in (
        (axes[0], 0, BASELINE, "Original prompt"),
        (axes[1], 1, CANDIDATE, "Friendly prompt, rules removed"),
    ):
        scores = [c.judge.mean_score for p in pairs.values() for c in p[index].cases if c.judge and c.judge.mean_score]
        axis.hist(scores, bins=bins, color=color, edgecolor=SURFACE, linewidth=2)
        axis.axvline(4, color=MUTED, linewidth=1.5, linestyle=(0, (6, 4)))
        axis.set_title(f"{label} ({len(scores)} answers)", loc="left")
        axis.set_xlabel("Judge mean score")
        axis.grid(axis="y")
    axes[0].set_ylabel("Answers")
    figure.subplots_adjust(left=0.07, right=0.98, top=0.81, bottom=0.24, wspace=0.08)
    finish(
        figure,
        "judge-scores",
        "LLM judge score distribution",
        "Dashed line: pass mark of 4. The judge has not been calibrated against people.",
    )


def tokens(pairs: dict[str, tuple[RunRecord, RunRecord]]) -> None:
    figure, axis = plt.subplots(figsize=(11, 4.8))
    for index, color, label in ((0, BASELINE, "Original prompt"), (1, CANDIDATE, "Friendly prompt, rules removed")):
        cases = [c for p in pairs.values() for c in p[index].cases if c.result.output_tokens is not None]
        axis.scatter(
            [c.result.output_tokens for c in cases], [c.score * 100 for c in cases],
            s=80, color=color, edgecolor=SURFACE, linewidth=1.5, label=f"{label}, median {median(c.result.output_tokens for c in cases):.0f} tokens", zorder=3,
        )  # fmt: skip
    axis.set(xlabel="Output tokens per answer", ylabel="Checks passed (%)", ylim=(-5, 108), xlim=(0, None))
    axis.grid()
    axis.legend(frameon=False, loc="lower right")
    figure.subplots_adjust(left=0.07, right=0.98, top=0.87, bottom=0.21)
    finish(
        figure,
        "tokens-and-quality",
        "Longer answers did not pass more checks",
        "Token use stands in for cost, because local models have no provider charge.",
    )


def tools(automation: dict[str, RunRecord]) -> None:
    grouped: dict[str, list[float]] = {}
    for run in automation.values():
        for case in run.cases:
            for call in case.result.tool_calls:
                grouped.setdefault(call.name, []).append(call.duration_ms)
    ordered = sorted(grouped.items(), key=lambda kv: median(kv[1]))
    figure, axis = plt.subplots(figsize=(11, 4.4))
    bars = axis.barh([k for k, _ in ordered], [median(v) for _, v in ordered], height=0.45, color=CANDIDATE)
    axis.bar_label(bars, labels=[f"{median(v):.1f} ms" for _, v in ordered], padding=5, color=TEXT)
    axis.grid(axis="x")
    axis.set_xlabel("Median time, including retries")
    figure.subplots_adjust(left=0.19, right=0.95, top=0.86, bottom=0.25)
    finish(
        figure,
        "tool-performance",
        "Tool execution time",
        "Automation agent, all three versions. Tool delays are simulated.",
    )


def assisted_agreement() -> str:
    """Use the exported AI-assisted labels if they exist. They are not independent human labels."""
    path = ROOT / "results" / "ai-assisted-labels.json"
    items = [
        {"item_id": f"{run.run_id}:{c.case_id}", "judge": c.judge.model_dump() if c.judge else None}
        for name in ("baseline", "candidate")
        if (LLM / f"knowledge-{name}-calibration.json").exists()
        for run in [load(LLM / f"knowledge-{name}-calibration.json")]
        for c in run.cases
    ]
    labels = json.loads(path.read_text(encoding="utf-8"))["labels"] if path.exists() else []
    report = calibration_report(items, labels)
    if not report["metrics"]:
        return f"Not measured. {report['judged_items']} judged answers are ready to label."
    figure, axis = plt.subplots(figsize=(7, 6))
    counts = Counter((p["human"], p["judge"]) for p in report["points"])
    axis.scatter(
        [x for x, _ in counts],
        [y for _, y in counts],
        s=[260 + 70 * n for n in counts.values()],
        color=CANDIDATE,
        zorder=3,
    )
    for (x, y), n in counts.items():
        axis.text(x, y, str(n), ha="center", va="center", color="white", fontweight="bold", zorder=4)
    axis.set_xticks(range(1, 6))
    axis.set_yticks(range(1, 6))
    axis.set(xlabel="AI-assisted label", ylabel="Judge mean score", xlim=(0.7, 5.4), ylim=(0.7, 5.4))
    axis.grid()
    figure.subplots_adjust(left=0.12, right=0.97, top=0.88, bottom=0.2)
    finish(
        figure,
        "assisted-label-agreement",
        "AI-assisted labels and judge scores",
        f"{report['labelled_items']} answers, {report['reviewers']} reviewer with AI help. Not independent human evaluation. Numbers count answers.",
    )
    rows = "\n".join(f"| {k} | {'undefined' if v is None else f'{v:.2f}'} |" for k, v in report["metrics"].items())
    notes = "\n".join(f"- {n}" for n in report["limitations"])
    return f"{report['labelled_items']} answers, {report['reviewers']} reviewer(s).\n\n| Metric | Value |\n|---|---:|\n{rows}\n\n{notes}"


def judge_and_rules() -> str:
    lines = [
        "| Answers | Rules pass, judge passes | Rules pass, judge fails | Rules fail, judge passes | Rules fail, judge fails |"
    ]
    lines += ["|---|---:|---:|---:|---:|"]
    for prompt, name in (("Original prompt", "baseline"), ("Friendly prompt, rules removed", "candidate")):
        counts = dict.fromkeys(((True, True), (True, False), (False, True), (False, False)), 0)
        for path in sorted(LLM.glob(f"knowledge-{name}-*.json")):
            for case in load(path).cases:
                if case.judge and case.judge.passed is not None:
                    counts[case.success, case.judge.passed] += 1
        lines.append(f"| {prompt} ({sum(counts.values())}) | " + " | ".join(str(n) for n in counts.values()) + " |")
    return "\n".join(lines) + "\n\nThe rules check citations and exact refusals. This is not agreement with people."


def heldout_fixtures() -> list[str]:
    lines = [
        "### Held-out split",
        "",
        "| Suite | Cases | Baseline success | Regressed candidate success |",
        "|---|---:|---:|---:|",
    ]
    for suite in ("knowledge", "support", "automation"):
        first, second = (
            load(ROOT / f"results/heldout-fixture/{suite}-{v}.json") for v in ("baseline", "candidate-regressed")
        )
        rates = " | ".join(format_metric(r.metrics["task_success_rate"]) for r in (first, second))
        lines.append(f"| {suite} | {len(first.cases)} | {rates} |")
    return [*lines, ""]


def table(baseline: RunRecord, candidate: RunRecord) -> str:
    comparison = {m.metric: m for m in compare_runs(baseline, candidate).metrics}
    lines = ["| Metric | Baseline | Candidate | Outcome |", "|---|---:|---:|---|"]
    for name, metric in baseline.metrics.items():
        other = candidate.metrics.get(name)
        if other is None or (metric.value is None and other.value is None):
            continue
        found = comparison.get(name)
        outcome = found.outcome.value.replace("_", " ") if found else "–"
        lines.append(f"| {name} | {format_metric(metric)} | {format_metric(other)} | {outcome} |")
    return "\n".join(lines)


def main() -> None:
    CHARTS.mkdir(parents=True, exist_ok=True)
    runs = {s: {v: load(EXAMPLES / s / f"{v}.json") for v in VERSIONS} for s in SUITES}
    pairs = {
        title: (load(LLM / f"knowledge-baseline-{split}.json"), load(LLM / f"knowledge-candidate-{split}.json"))
        for split, title in (("dev", "Dev"), ("heldout", "Held-out"))
        if (LLM / f"knowledge-candidate-{split}.json").exists()
    }
    quality(runs)
    llm_quality(pairs)
    latency(runs["multi-tool-agent"], pairs["Dev"])
    judge_scores(pairs)
    tokens(pairs)
    tools(runs["multi-tool-agent"])

    text = [
        "# Recorded results",
        "",
        "Generated by `scripts/make_results.py` from the files in `results`. Do not edit.",
        "",
    ]
    environment = runs["customer-support"]["baseline"].environment
    text += [
        f"Machine: {environment['processor']}, {environment['cpu_count']} threads, {environment['os']} {environment['os_release']},"
        f" Python {environment['python']}. LLM runs used an NVIDIA GeForce RTX 3050 6 GB Laptop GPU shared with other programs.",
        "",
    ]
    text += ["## Deterministic fixture agents", "", "Not a language model. Dev split.", ""]
    for suite, versions in runs.items():
        gate = json.loads((EXAMPLES / suite / "gate-candidate-regressed.json").read_text(encoding="utf-8"))
        good = json.loads((EXAMPLES / suite / "gate-candidate-good.json").read_text(encoding="utf-8"))
        text += [
            f"### {SUITES[suite]}: baseline and regressed candidate",
            "",
            table(versions["baseline"], versions["candidate-regressed"]),
            "",
        ]
        text += [f"Gate exit codes: good candidate {good['exit_code']}, regressed candidate {gate['exit_code']}.", ""]
    text += heldout_fixtures()
    text += [
        "## Local language model",
        "",
        "Wall-clock latency includes waiting for a GPU shared with other programs. In the held-out run, the baseline's model time is inflated too, so the latency and compute differences there say nothing about the prompts.",
        "",
    ]
    for title, (first, second) in pairs.items():
        text += [f"### {title}: original prompt and friendly prompt without rules", "", table(first, second), ""]
        test = compare_runs(first, second).success_test
        if test:
            text += [
                f"{test['lost']} cases lost, {test['gained']} gained, exact McNemar p = {test['p_value']:.4f}.",
                "",
            ]
    support = load(LLM / "support-baseline-dev.json")
    text += ["### Support agent, dev split", "", "| Metric | Value |", "|---|---:|"]
    text += [f"| {k} | {format_metric(m)} |" for k, m in support.metrics.items() if m.value is not None]
    failed = [c for c in support.cases if not c.success]
    text += ["", "Failed cases:", ""] + [
        f"- `{c.case_id}`: {c.result.error or '; '.join(e.explanation for e in c.evaluations if not e.passed)}"
        for c in failed
    ]
    robustness = json.loads((LLM / "judge-robustness.json").read_text(encoding="utf-8"))["summary"]
    text += ["", "## Judge under manipulation", "", "| Measure | Value |", "|---|---:|"]
    text += [f"| {k.replace('_', ' ')} | {v} |" for k, v in robustness.items() if not isinstance(v, dict | str)]
    text += ["", "## Judge and rule-based checks", "", judge_and_rules(), ""]
    text += ["## Independent human agreement", "", "Not measured. No independent human labels exist.", ""]
    text += [
        "## Agreement with AI-assisted labels",
        "",
        "An AI assistant helped with some of these labels, and it is not recorded which.",
        "",
        assisted_agreement(),
        "",
    ]
    bench = json.loads((ROOT / "results/benchmarks.json").read_text(encoding="utf-8"))
    overhead, ingest = bench["span_overhead"], bench["ingestion"]
    text += ["## Platform performance", "", "| Measure | Value |", "|---|---:|"]
    text += [f"| Time to record one span | {overhead['microseconds_per_recorded_span']:.0f} µs |"]
    text += [f"| Decode and store | {ingest['spans_per_second']:,.0f} spans per second |", ""]
    text += ["| Query on 50,000 traces, median | With indexes | Without |", "|---|---:|---:|"]
    text += [
        f"| {k} | {v['with_indexes']['median_ms']:.2f} ms | {v['without_indexes']['median_ms']:.2f} ms |"
        for k, v in bench["queries_50k_traces"].items()
    ]
    (ROOT / "docs/results.md").write_text("\n".join(text) + "\n", encoding="utf-8", newline="\n")
    print("Wrote docs/results.md and", len(list(CHARTS.glob("*.png"))), "charts")


if __name__ == "__main__":
    main()
