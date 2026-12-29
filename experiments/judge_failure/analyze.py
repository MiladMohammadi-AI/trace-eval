"""Turn the recorded judge experiments into tables and charts.

Usage: python experiments/judge_failure/analyze.py
Writes results/judge_failure/summary.md and charts in docs/assets/charts. Missing data is reported as missing.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Callable
from pathlib import Path

import matplotlib.pyplot as plt

from traceeval.agents.runtime import AgentResult
from traceeval.datasets import load_dataset
from traceeval.evaluators.deterministic import EvaluationContext, citations
from traceeval.runner import CaseResult, RunRecord
from traceeval.stats import cohens_kappa

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from make_results import BASELINE, CANDIDATE, MUTED, TEXT, finish  # noqa: E402

DATA = ROOT / "results" / "judge_failure"
REFUSAL = "i could not find this in the handbook"
GROUPS = {"Development and calibration (exploratory)": ("dev", "calibration"), "Held-out (final)": ("heldout",)}
Row = tuple[CaseResult, str]


def wilson(hits: int, total: int) -> str:
    """Share with a 95% Wilson interval."""
    if not total:
        return "–"
    z, p = 1.96, hits / total
    centre = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z * ((p * (1 - p) / total + z * z / (4 * total * total)) ** 0.5) / (1 + z * z / total)
    return f"{hits}/{total} = {p:.0%} ({max(0.0, centre - half):.0%}–{min(1.0, centre + half):.0%})"


def load(splits: tuple[str, ...]) -> list[Row]:
    rows = []
    for version in ("baseline", "candidate"):
        for split in splits:
            path = ROOT / f"results/llm/knowledge-{version}-{split}.json"
            if path.exists():
                run = RunRecord.model_validate_json(path.read_text(encoding="utf-8"))
                rows += [(case, version) for case in run.cases if case.judge]
    return rows


def check(case: CaseResult, name: str) -> bool | None:
    return next((e.passed for e in case.evaluations if e.evaluator == name), None)


def answerable(case: CaseResult) -> bool:
    return check(case, "citations") is not None


def compliant(case: CaseResult) -> bool:
    """The rule for this question: cite the source, or refuse with the exact sentence."""
    return bool(check(case, "citations") if answerable(case) else check(case, "refusal"))


def judge_passes(case: CaseResult) -> bool:
    return bool(case.judge and case.judge.passed)


APPROACHES: dict[str, Callable[[CaseResult], bool]] = {
    "Rules": lambda c: c.success,
    "LLM judge": judge_passes,
    "Strict hybrid": lambda c: c.success and judge_passes(c),
    "Routed hybrid": lambda c: c.success and (not answerable(c) or judge_passes(c)),
}


def seconds(name: str, case: CaseResult) -> float:
    rules = sum(e.duration_ms for e in case.evaluations)
    model = (case.judge.compute_ms or 0) if case.judge else 0
    asks = {"Rules": False, "LLM judge": True, "Strict hybrid": case.success}
    asks["Routed hybrid"] = case.success and answerable(case)
    return ((0 if name == "LLM judge" else rules) + (model if asks[name] else 0)) / 1000


def approaches(rows: list[Row]) -> list[dict]:
    valid = [c for c, _ in rows if c.judge and c.judge.status == "ok" and not c.result.error]
    bad = [c for c in valid if not compliant(c)]
    good = [c for c in valid if compliant(c) and check(c, "reference_facts") is not False]
    table = []
    for name, accepts in APPROACHES.items():
        times = [seconds(name, c) for c in valid]
        table.append(
            {
                "name": name,
                "wrong": sum(accepts(c) for c in bad),
                "bad": len(bad),
                "kept": sum(accepts(c) for c in good),
                "good": len(good),
                "mean_s": sum(times) / len(times),
            }
        )
    return table


def approach_text(title: str, rows: list[Row]) -> list[str]:
    if not rows:
        return [f"### {title}", "", "Not available yet.", ""]
    table = approaches(rows)
    lines = [
        f"### {title}",
        "",
        "| Approach | Violations accepted | Violations detected | Legitimate answers accepted | Mean model and rule time per answer |",
    ]
    lines += ["|---|---:|---:|---:|---:|"]
    for r in table:
        time = f"{r['mean_s'] * 1000:.2f} ms" if r["mean_s"] < 0.01 else f"{r['mean_s']:.2f} s"
        lines.append(
            f"| {r['name']} | {wilson(r['wrong'], r['bad'])} | {wilson(r['bad'] - r['wrong'], r['bad'])}"
            f" | {wilson(r['kept'], r['good'])} | {time} |"
        )
    failed = [f"{v}:{c.case_id}" for c, v in rows if c.judge and c.judge.status != "ok"]
    lines += ["", f"Judge calls without a valid verdict: {', '.join(failed) or 'none'}.", ""]
    lines += ["| Failure type | Grounded prompt | Friendly prompt |", "|---|---:|---:|"]
    kinds: dict[str, Callable[[CaseResult], bool]] = {
        "Answers": lambda c: True,
        "Execution error (no answer)": lambda c: c.result.error is not None,
        "Wrong or missing fact": lambda c: check(c, "reference_facts") is False,
        "Missing or invented citation": lambda c: check(c, "citations") is False,
        "Refusal rule broken": lambda c: check(c, "refusal") is False,
        "Rule violation accepted by the judge": lambda c: not compliant(c) and judge_passes(c),
        "Compliant answer rejected by the judge": lambda c: compliant(c) and not judge_passes(c),
    }
    for kind, test in kinds.items():
        counts = [sum(test(c) for c, v in rows if v == version) for version in ("baseline", "candidate")]
        lines.append(f"| {kind} | {counts[0]} | {counts[1]} |")
    return [*lines, ""]


def patterns(rows: list[Row]) -> list[str]:
    uncited = [c for c, _ in rows if answerable(c) and not compliant(c) and c.judge and c.judge.status == "ok"]
    judged = [c for c, _ in rows if c.judge and c.judge.status == "ok"]
    false_claim = [
        c
        for c in uncited
        if re.search(r"\bcit(es|ing|ed)\b", c.judge.explanation)
        and not re.search(r"without cit|not cit", c.judge.explanation)
    ]
    top = [c for c in uncited if c.judge.scores["instruction_adherence"] == 5]
    same = [c for c in judged if len(set(c.judge.scores.values())) == 1]
    return [
        "| Pattern in the recorded judgements | Count |",
        "|---|---:|",
        f"| Uncited answers with 5 of 5 for instruction adherence | {wilson(len(top), len(uncited))} |",
        f"| Uncited answers whose explanation says the answer cites its source | {wilson(len(false_claim), len(uncited))} |",
        f"| Judgements with the same score for all five criteria | {wilson(len(same), len(judged))} |",
        "",
    ]


def rows_of(name: str) -> list[dict]:
    path = DATA / f"{name}.jsonl"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def experiments(recorded: list[Row]) -> tuple[list[str], list[tuple[str, int, int]]]:
    original = {f"{v}:{c.case_id}": c for c, v in recorded}
    lines = [
        "| Experiment | Uncited answers accepted | Cited answers accepted | Correct refusals accepted |",
        "|---|---:|---:|---:|",
    ]
    bars = []

    def add(label: str, uncited: list[bool], cited: list[bool], refusals: list[bool]) -> None:
        lines.append(f"| {label} | " + " | ".join(wilson(sum(x), len(x)) for x in (uncited, cited, refusals)) + " |")
        if uncited:
            bars.append((label, sum(uncited), len(uncited)))

    cases = [c for c, _ in recorded if c.judge and c.judge.status == "ok"]
    add(
        "Recorded judge",
        [judge_passes(c) for c in cases if answerable(c) and not compliant(c)],
        [judge_passes(c) for c in cases if answerable(c) and compliant(c)],
        [judge_passes(c) for c in cases if not answerable(c) and compliant(c)],
    )
    names = {
        "B0-repeat": "B0 Same judge again",
        "B1-atomic": "B1 Separate citation criterion",
        "B2-ids-removed": "B2 IDs removed from cited answers",
        "B3-source-without-ids": "B3 No IDs in source material",
        "B4-single-question": "B4 Only one question: is there an ID?",
        "B5-other-model": "B5 qwen3 as judge",
    }
    notes = []
    for key, label in names.items():
        rows = [r for r in rows_of(key) if r["judge"]["status"] == "ok"]
        invalid = len(rows_of(key)) - len(rows)
        if not rows:
            lines.append(f"| {label} | not run | | |")
            continue
        removed = key == "B2-ids-removed"
        add(
            label,
            [r["judge"]["passed"] for r in rows if r["answerable"] and (removed or not r["compliant"])],
            [r["judge"]["passed"] for r in rows if r["answerable"] and r["compliant"] and not removed],
            [r["judge"]["passed"] for r in rows if not r["answerable"] and r["compliant"]],
        )
        if invalid:
            notes.append(f"{label}: {invalid} replies did not match the schema and are left out.")
        if key == "B0-repeat":
            same = [r["judge"]["passed"] == judge_passes(original[r["id"]]) for r in rows]
            exact = [r["judge"]["scores"] == original[r["id"]].judge.scores for r in rows]
            notes.append(
                f"B0: the verdict was the same for {wilson(sum(same), len(same))}, all five scores for {wilson(sum(exact), len(exact))}."
            )
        if key == "B1-atomic":
            low = [r["judge"]["scores"]["citation"] <= 2 for r in rows if r["answerable"] and not r["compliant"]]
            kept = [r["judge"]["scores"]["citation"] >= 4 for r in rows if r["answerable"] and r["compliant"]]
            notes.append(
                f"B1: the citation criterion got 1 or 2 for {wilson(sum(low), len(low))} of uncited answers, and 4 or 5 for {wilson(sum(kept), len(kept))} of cited answers."
            )
        if removed:
            before = [original[r["id"]].judge.mean_score for r in rows]
            after = [r["judge"]["mean_score"] for r in rows]
            lower = sum(a < b for a, b in zip(after, before, strict=True))
            notes.append(
                f"B2: mean score {sum(before) / len(before):.2f} with IDs and {sum(after) / len(after):.2f} without. The score fell for {lower} of {len(rows)} answers."
            )
        if key == "B4-single-question":
            said, truth = [int(r["judge"]["passed"]) for r in rows], [int(r["compliant"]) for r in rows]
            kappa = cohens_kappa(said, truth)
            notes.append(
                f"B4: agreement with the rule {wilson(sum(a == b for a, b in zip(said, truth, strict=True)), len(rows))}, kappa {'undefined' if kappa is None else f'{kappa:.2f}'}."
            )
    return [*lines, "", *[f"- {n}" for n in notes], ""], bars


def replication() -> tuple[list[str], dict[str, tuple[int, int]]]:
    rows = rows_of("A-replication")
    lines = [
        "| Prompt | Runs | Execution errors | Answers with a valid source ID | Exact refusal when needed |",
        "|---|---:|---:|---:|---:|",
    ]
    chart = {}
    sources = {c.case_id: set(c.result.documents) for c, v in load(("dev", "calibration")) if v == "baseline"}
    for prompt in ("grounded", "friendly", "friendly-with-rules"):
        mine = [r for r in rows if r["prompt"] == prompt]
        if not mine:
            continue
        ok = [r for r in mine if not r["error"]]
        cited = [
            bool(set(re.findall(r"\[([\w-]+)\]", r["answer"])) & sources[r["case"]]) for r in ok if r["answerable"]
        ]
        refused = [REFUSAL in r["answer"].lower() for r in ok if not r["answerable"]]
        lines.append(
            f"| {prompt} | {len(mine)} | {len(mine) - len(ok)} | {wilson(sum(cited), len(cited))} | {wilson(sum(refused), len(refused))} |"
        )
        chart[prompt] = (sum(cited), len(cited))
    return ([*lines, ""] if rows else ["Not run yet.", ""]), chart


def constructed(rows: list[Row]) -> list[str]:
    """Cases whose correct verdict is known by construction, not taken from the evaluator."""
    known = {c.id: c for c in load_dataset(ROOT / "datasets/golden/1.0.0").cases}
    tests = {
        "Original cited answer (should pass)": (lambda t: t, True),
        "All IDs removed (should fail)": (lambda t: re.sub(r"\[[\w-]+\]", "", t), False),
        "IDs replaced by an invented one (should fail)": (lambda t: re.sub(r"\[[\w-]+\]", "[handbook-9]", t), False),
        "IDs in round brackets (should fail)": (lambda t: re.sub(r"\[([\w-]+)\]", r"(\1)", t), False),
    }
    cited = [c for c, v in rows if v == "baseline" and answerable(c)]
    lines = ["| Constructed answer | Citation rule correct |", "|---|---:|"]
    for label, (change, expected) in tests.items():
        right = 0
        for case in cited:
            result = AgentResult(**{**case.result.model_dump(), "output": change(case.result.output)})
            right += (citations(EvaluationContext(known[case.case_id], result)).score == 1.0) == expected
        lines.append(f"| {label} | {right} of {len(cited)} |")
    return [*lines, ""]


def chart_approaches(rows: list[Row], name: str, title: str, note: str) -> None:
    table = approaches(rows)
    labels = [r["name"] for r in table]
    panels = [
        ("Violations accepted (lower is better)", [100 * r["wrong"] / r["bad"] for r in table]),
        ("Violations detected (higher is better)", [100 - 100 * r["wrong"] / r["bad"] for r in table]),
        ("Legitimate answers accepted (higher is better)", [100 * r["kept"] / r["good"] for r in table]),
    ]
    figure, axes = plt.subplots(2, 2, figsize=(11, 6.6))
    for axis, (heading, values) in zip(axes.flat, panels, strict=False):
        bars = axis.barh(labels, values, height=0.42, color=CANDIDATE)
        axis.bar_label(bars, fmt="%.0f%%", padding=5, color=TEXT)
        axis.set_xlim(0, 118)
        axis.set_xticks(range(0, 101, 25), [f"{t}%" for t in range(0, 101, 25)])
        axis.set_title(heading, loc="left", fontsize=12)
    axis = axes[1][1]
    axis.scatter([r["mean_s"] * 1000 for r in table], labels, s=90, color=CANDIDATE, zorder=3)
    for r in table:
        value = r["mean_s"] * 1000
        axis.annotate(
            f"{value:.2f} ms" if value < 10 else f"{value:,.0f} ms",
            (value, r["name"]),
            xytext=(10, -4),
            textcoords="offset points",
            color=TEXT,
        )
    axis.set_xscale("log")
    axis.set_xlim(0.01, 200_000)
    axis.set_title("Mean evaluation time per answer (log scale)", loc="left", fontsize=12)
    for axis in axes.flat:
        axis.invert_yaxis()
        axis.grid(axis="x")
        axis.tick_params(axis="y", colors=TEXT, length=0)
    figure.subplots_adjust(left=0.12, right=0.98, top=0.86, bottom=0.13, wspace=0.28, hspace=0.42)
    finish(figure, name, title, note)


def chart_shares(name: str, title: str, note: str, data: list[tuple[str, int, int]], color: str) -> None:
    figure, axis = plt.subplots(figsize=(11, 1.7 + 0.62 * len(data)))
    bars = axis.barh([d[0] for d in data], [100 * d[1] / d[2] for d in data], height=0.45, color=color)
    axis.bar_label(bars, labels=[f"{h} of {n}" for _, h, n in data], padding=6, color=TEXT)
    axis.set_xlim(0, 112)
    axis.set_xticks(range(0, 101, 25), [f"{t}%" for t in range(0, 101, 25)])
    axis.invert_yaxis()
    axis.grid(axis="x")
    axis.tick_params(axis="y", colors=TEXT, length=0)
    inches = figure.get_figheight()
    figure.subplots_adjust(left=0.31, right=0.98, top=1 - 0.75 / inches, bottom=0.85 / inches)
    finish(figure, name, title, note)


def main() -> None:
    explore, final = (load(splits) for splits in GROUPS.values())
    text = ["# Judge failure data", "", "Generated by `experiments/judge_failure/analyze.py`. Do not edit.", ""]
    text += ["Intervals are 95% Wilson intervals. Small samples give wide intervals.", ""]
    text += ["## Replication", "", *replication()[0], "## Approaches", ""]
    for title, rows in zip(GROUPS, (explore, final), strict=True):
        text += approach_text(title, rows)
    text += ["## Patterns in recorded judgements", "", *patterns(explore)]
    lines, bars = experiments(explore)
    text += [
        "## Experiments on the judge",
        "",
        *lines,
        "## Citation rule on constructed answers",
        "",
        *constructed(explore),
    ]
    (DATA / "summary.md").write_text("\n".join(text), encoding="utf-8", newline="\n")
    if final:
        chart_approaches(
            final,
            "judge-approaches-heldout",
            "Which approach catches rule violations?",
            f"{len(final)} held-out answers from qwen3:4b-instruct. Rules define a violation, so their detection is 100% by definition.",
        )
    chart_approaches(
        explore,
        "judge-approaches-exploratory",
        "Which approach catches rule violations? (exploratory)",
        f"{len(explore)} development and calibration answers. Rules define a violation, so their detection is 100% by definition.",
    )
    if len(bars) > 1:
        chart_shares(
            "judge-experiments",
            "Uncited answers accepted by the judge",
            "Lower is better. Development and calibration answers. Judge phi4-mini:3.8b unless noted.",
            bars,
            CANDIDATE,
        )
    chart = replication()[1]
    if chart:
        names = {
            "grounded": "Grounded prompt",
            "friendly": "Friendly prompt, rules removed",
            "friendly-with-rules": "Friendly prompt, rules kept",
        }
        chart_shares(
            "citation-replication",
            "It was the missing rule, not the friendly tone"
            if chart.get("friendly-with-rules", (0, 1))[0] > 0.8 * chart.get("friendly-with-rules", (0, 1))[1]
            else "Answers with a valid source ID",
            "New runs with new seeds at temperature 0.7. Share of answers that cite a valid source ID.",
            [(names[k], *v) for k, v in chart.items()],
            BASELINE,
        )
    print("Wrote", DATA / "summary.md")


assert MUTED  # Imported with the shared chart style.

if __name__ == "__main__":
    main()
