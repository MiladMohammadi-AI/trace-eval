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
from statistics import median

import matplotlib.pyplot as plt

from traceeval.agents.runtime import AgentResult
from traceeval.datasets import Case, load_dataset
from traceeval.evaluators.deterministic import EvaluationContext, citations, reference_facts
from traceeval.runner import CaseResult, RunRecord
from traceeval.stats import cohens_kappa, mcnemar_exact

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(Path(__file__).resolve().parent)]
from human import agreement, table  # noqa: E402
from make_results import BASELINE, CANDIDATE, MUTED, TEXT, finish  # noqa: E402

DATA = ROOT / "results" / "judge_failure"
REFUSAL = "i could not find this in the handbook"
GROUPS = {
    "Held-out (final)": ("heldout",),
    "Development (exploratory)": ("dev",),
    "Calibration (exploratory)": ("calibration",),
    "Development and calibration together (exploratory)": ("dev", "calibration"),
}
# Read all matches by hand before trusting this pattern.
CLAIM = re.compile(r"\bcit(?:es|ing|ed)\b|with the source ID")
DENIAL = re.compile(r"(?:without|not|no) cit|does not (?:include|contain|provide)[^.]*(?:source|ID|citation)", re.I)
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


def calls(name: str, case: CaseResult) -> bool:
    """Does this approach need the judge for this answer?"""
    asks = {"Rules": False, "LLM judge": True, "Strict hybrid": case.success}
    asks["Routed hybrid"] = case.success and answerable(case)
    return asks[name]


def seconds(name: str, case: CaseResult) -> float:
    rules = sum(e.duration_ms for e in case.evaluations)
    model = (case.judge.compute_ms or 0) if case.judge else 0
    return ((0 if name == "LLM judge" else rules) + (model if calls(name, case) else 0)) / 1000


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
                "calls": sum(calls(name, c) for c in valid),
                "median_s": median(times),
                "max_s": max(times),
            }
        )
    return table


def duration(value: float) -> str:
    return f"{value * 1000:.2f} ms" if value < 0.05 else f"{value:.1f} s"


def approach_text(title: str, rows: list[Row]) -> list[str]:
    if not rows:
        return [f"### {title}", "", "Not available yet.", ""]
    table = approaches(rows)
    lines = [
        f"### {title}",
        "",
        "| Approach | Violations accepted | Violations detected | Legitimate answers accepted | Judge calls | Median time per answer | Mean | Longest |",
    ]
    lines += ["|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in table:
        time = " | ".join(duration(r[k]) for k in ("median_s", "mean_s", "max_s"))
        lines.append(
            f"| {r['name']} | {wilson(r['wrong'], r['bad'])} | {wilson(r['bad'] - r['wrong'], r['bad'])}"
            f" | {wilson(r['kept'], r['good'])} | {r['calls']} | {time} |"
        )
    failed = [f"{v}:{c.case_id}" for c, v in rows if c.judge and c.judge.status != "ok"]
    lines += ["", f"Judge calls without a valid verdict: {', '.join(failed) or 'none'}.", ""]
    lines += ["| Failure type | Original prompt | Friendly prompt, rules removed |", "|---|---:|---:|"]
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


def claims_citation(explanation: str) -> bool:
    return bool(CLAIM.search(explanation)) and not DENIAL.search(explanation)


def patterns(splits: dict[str, list[Row]]) -> list[str]:
    lines = ["| Pattern in the recorded judgements | " + " | ".join(splits) + " |", "|---|" + "---:|" * len(splits)]
    cells: dict[str, list[str]] = {}
    for rows in splits.values():
        judged = [c for c, _ in rows if c.judge and c.judge.status == "ok"]
        uncited = [c for c in judged if answerable(c) and not compliant(c)]
        top = [c for c in uncited if c.judge.scores["instruction_adherence"] == 5]
        claims = [c for c in uncited if claims_citation(c.judge.explanation)]
        same = [c for c in judged if len(set(c.judge.scores.values())) == 1]
        low = [c for c in uncited if c.judge.scores["instruction_adherence"] < 3]
        for label, hits, total in (
            ("Uncited answers with 5 of 5 for instruction adherence", top, uncited),
            ("Uncited answers whose explanation says that a source is cited", claims, uncited),
            ("Uncited answers rejected because of instruction adherence", low, uncited),
            ("Judgements with the same score for all five criteria", same, judged),
        ):
            cells.setdefault(label, []).append(wilson(len(hits), len(total)))
    return [*lines, *[f"| {k} | " + " | ".join(v) + " |" for k, v in cells.items()], ""]


def rejections(splits: dict[str, list[Row]]) -> list[str]:
    lines = ["| Split | Rejected violation | Rule broken | Criteria scored below 3 |", "|---|---|---|---|"]
    for split, rows in splits.items():
        for case, _ in rows:
            if case.judge and case.judge.status == "ok" and not compliant(case) and not judge_passes(case):
                low = [k.replace("_", " ") for k, v in case.judge.scores.items() if v < 3]
                broken = "citation" if answerable(case) else "refusal sentence"
                lines.append(f"| {split} | {case.case_id} | {broken} | {', '.join(low) or 'none, mean below 4'} |")
    return [*lines, ""]


def added_value(splits: dict[str, list[Row]]) -> list[str]:
    """Answers that the rules accept and a hybrid rejects. Only these can show value beyond the rules."""
    lines = [
        "| Split | Hybrid | Extra rejections beyond rules | Of these, no failed fact check | Answers |",
        "|---|---|---:|---:|---|",
    ]
    for split, rows in splits.items():
        valid = [(c, v) for c, v in rows if c.judge and c.judge.status == "ok"]
        for name in ("Strict hybrid", "Routed hybrid"):
            extra = [(c, v) for c, v in valid if c.success and not APPROACHES[name](c)]
            correct = [c for c, _ in extra if check(c, "reference_facts") is not False]
            names = ", ".join(f"{c.case_id} ({'grounded' if v == 'baseline' else 'friendly'})" for c, v in extra)
            lines.append(f"| {split} | {name} | {len(extra)} | {len(correct)} | {names or 'none'} |")
    return [*lines, ""]


def human_labels() -> list[str]:
    """Labels come from the exported review only. They are never created here."""
    path = ROOT / "results" / "human-labels.json"
    if not path.exists():
        return ["Not measured. No human labels have been exported.", ""]
    return human_text(json.loads(path.read_text(encoding="utf-8")))


def human_text(export: dict) -> list[str]:
    answers = {}
    for version in ("baseline", "candidate"):
        file = ROOT / f"results/llm/knowledge-{version}-calibration.json"
        run = RunRecord.model_validate_json(file.read_text(encoding="utf-8"))
        answers |= {f"{run.run_id}:{c.case_id}": c for c in run.cases if c.judge and c.judge.status == "ok"}
    lines = []
    for reviewer in sorted({x["reviewer"] for x in export["labels"]}):
        mine = [
            (x, answers[x["item_id"]])
            for x in export["labels"]
            if x["reviewer"] == reviewer and x["item_id"] in answers
        ]
        questions = [c.case_id for _, c in mine]
        accepts = [x["passed"] for x, _ in mine]
        rows = [
            (f"Accept: {name}", agreement(accepts, [test(c) for _, c in mine], questions))
            for name, test in APPROACHES.items()
        ]
        rules = [(bool(x["follows_rules"]), c) for x, c in mine if x["follows_rules"] is not None]
        if rules:
            ids = [c.case_id for _, c in rules]
            said = [f for f, _ in rules]
            rows.append(("Follows the rules: Rules", agreement(said, [compliant(c) for _, c in rules], ids)))
            scores = [c.judge.scores["instruction_adherence"] >= 4 for _, c in rules]
            rows.append(("Follows the rules: LLM judge (instruction 4 or 5)", agreement(said, scores, ids)))
        facts = [
            (bool(x["content_correct"]), c)
            for x, c in mine
            if x["content_correct"] is not None and check(c, "reference_facts") is not None
        ]
        if facts:
            truth = [bool(check(c, "reference_facts")) for _, c in facts]
            rows.append(
                ("Content correct: fact check", agreement([f for f, _ in facts], truth, [c.case_id for _, c in facts]))
            )
        lines += [f"{len(mine)} answers from {len(set(questions))} questions, one reviewer.", "", *table(rows)]
    return lines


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
        claims = [
            claims_citation(r["judge"]["explanation"])
            for r in rows
            if r["answerable"] and (removed or not r["compliant"])
        ]
        if key != "B4-single-question":
            notes.append(
                f"{label}: the explanation says that a source is cited for {wilson(sum(claims), len(claims))} uncited answers."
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
    known = {c.id: c for c in load_dataset(ROOT / "datasets/golden/1.0.0").cases}
    solid: dict[str, dict[str, bool]] = {}
    lines = [
        "| Prompt | Runs | Execution errors | Answers with a valid source ID | Exact refusal when needed | All expected facts |",
        "|---|---:|---:|---:|---:|---:|",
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
        facts = [has_facts(known[r["case"]], r["answer"]) for r in ok if r["answerable"]]
        shares = " | ".join(wilson(sum(x), len(x)) for x in (cited, refused, facts))
        lines.append(f"| {prompt} | {len(mine)} | {len(mine) - len(ok)} | {shares} |")
        both: dict[str, bool] = {}
        for r, hit in zip([r for r in ok if r["answerable"]], cited, strict=True):
            both[r["case"]] = both.get(r["case"], True) and hit
        solid[prompt] = both
        chart[prompt] = (sum(cited), len(cited))
    if len(solid) == 3:
        lines += [
            "",
            "| Effect on citations | Compared prompts | Questions cited with both seeds | Lost | Gained | Exact McNemar p |",
        ]
        lines += ["|---|---|---:|---:|---:|---:|"]
        for label, first, second in (
            ("Friendly tone, rules kept", "grounded", "friendly-with-rules"),
            ("Rules removed, friendly tone kept", "friendly-with-rules", "friendly"),
            ("Both changes", "grounded", "friendly"),
        ):
            shared = sorted(solid[first].keys() & solid[second].keys())
            before, after = [solid[first][k] for k in shared], [solid[second][k] for k in shared]
            test = mcnemar_exact(before, after)
            lost = sum(a and not b for a, b in zip(before, after, strict=True))
            gained = sum(b and not a for a, b in zip(before, after, strict=True))
            p = "< 0.0001" if test["p_value"] < 0.0001 else f"{test['p_value']:.3f}"
            lines.append(
                f"| {label} | {first} → {second} | {sum(before)} → {sum(after)} of {len(shared)} | {lost} | {gained} | {p} |"
            )
    return ([*lines, ""] if rows else ["Not run yet.", ""]), chart


def has_facts(case: Case, answer: str) -> bool:
    result = AgentResult(output=answer)
    return reference_facts(EvaluationContext(case, result)).score == 1.0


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


def judge_use(rows: list[Row]) -> str:
    used = {r["name"]: r["calls"] for r in approaches(rows)}
    return f"The hybrids asked the judge for {used['Strict hybrid']} (strict) and {used['Routed hybrid']} (routed) answers."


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
    axis.scatter([r["median_s"] * 1000 for r in table], labels, s=90, color=CANDIDATE, zorder=3)
    for r in table:
        value = r["median_s"] * 1000
        axis.annotate(
            f"{value:.2f} ms" if value < 10 else f"{value:,.0f} ms",
            (value, r["name"]),
            xytext=(10, -4),
            textcoords="offset points",
            color=TEXT,
        )
    axis.set_xscale("log")
    axis.set_ylim(-0.5, len(table) - 0.5)
    axis.minorticks_off()
    axis.set_xlim(0.01, 200_000)
    axis.set_title("Median evaluation time per answer (log scale)", loc="left", fontsize=12)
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
    groups = {title: load(splits) for title, splits in GROUPS.items()}
    final, dev, calibration, explore = groups.values()
    splits = {"Development": dev, "Calibration": calibration, "Held-out": final}
    text = ["# Judge failure data", "", "Generated by `experiments/judge_failure/analyze.py`. Do not edit.", ""]
    text += ["Intervals are 95% Wilson intervals. Small samples give wide intervals.", ""]
    text += ["## Replication", "", *replication()[0], "## Approaches", ""]
    for title, rows in groups.items():
        text += approach_text(title, rows)
    text += ["## Value of the hybrids beyond rules", "", *added_value(splits)]
    text += ["## Patterns in recorded judgements", "", *patterns(splits)]
    text += ["## Why the judge rejected some violations", "", *rejections(splits)]
    text += ["## Human labels (calibration answers)", "", *human_labels()]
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
            f"{len(final)} held-out answers. Rules define a violation, so they detect 100% by definition. {judge_use(final)}",
        )
    chart_approaches(
        explore,
        "judge-approaches-exploratory",
        "Which approach catches rule violations? (exploratory)",
        f"{len(explore)} development and calibration answers. Rules define a violation, so they detect 100% by definition. {judge_use(explore)}",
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
            "grounded": "Original prompt",
            "friendly": "Friendly prompt, rules removed",
            "friendly-with-rules": "Friendly prompt, rules kept",
        }
        chart_shares(
            "citation-replication",
            "Answers that cite a valid source ID",
            "20 answerable questions, 2 new seeds, temperature 0.7. Development and calibration questions.",
            [(names[k], *v) for k, v in chart.items()],
            BASELINE,
        )
    print("Wrote", DATA / "summary.md")


assert MUTED  # Imported with the shared chart style.

if __name__ == "__main__":
    main()
