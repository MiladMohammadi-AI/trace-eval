"""Agreement between genuine human labels and LLM judge results."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from traceeval.stats import bootstrap_ci, cohens_kappa, spearman

MINIMUM_ITEMS = 20


def _binary(human: list[bool], judge: list[bool]) -> dict[str, float | None]:
    """Agreement with "fail" as the positive class: the judge's job is catching bad answers."""
    pairs = list(zip(human, judge, strict=True))
    hits = sum(not h and not j for h, j in pairs)
    flagged = sum(not j for j in judge)
    bad = sum(not h for h in human)
    precision = hits / flagged if flagged else None
    recall = hits / bad if bad else None
    f1 = None
    if precision is not None and recall is not None:
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "agreement_rate": sum(h == j for h, j in pairs) / len(pairs),
        "cohens_kappa": cohens_kappa([int(h) for h in human], [int(j) for j in judge]),
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def calibration_report(items: list[dict[str, Any]], labels: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare labels with judge records. Without labels, every metric is ``None``."""
    judged = {i["item_id"]: i for i in items if (i.get("judge") or {}).get("status") == "ok"}
    by_item: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for label in labels:
        by_item[label["item_id"]].append(label)
    reviewers = sorted({label["reviewer"] for label in labels})
    human: list[bool] = []
    judge: list[bool] = []
    human_scores: list[float] = []
    judge_scores: list[float] = []
    disagreements: list[dict[str, Any]] = []
    for item_id, item in judged.items():
        votes = by_item.get(item_id)
        if not votes:
            continue
        passes = sum(v["passed"] for v in votes)
        if passes * 2 == len(votes):
            continue  # Reviewers are split evenly; there is no majority to compare with.
        verdict = passes * 2 > len(votes)
        record = item["judge"]
        human.append(verdict)
        judge.append(record["passed"])
        human_scores.append(sum(v["score"] for v in votes) / len(votes))
        judge_scores.append(record["mean_score"])
        if verdict != record["passed"]:
            disagreements.append(
                {
                    "item_id": item_id,
                    "human_passed": verdict,
                    "judge_passed": record["passed"],
                    "human_score": human_scores[-1],
                    "judge_score": record["mean_score"],
                    "justifications": [v["justification"] for v in votes],
                    "judge_explanation": record["explanation"],
                }
            )
    count = len(human)
    report: dict[str, Any] = {
        "status": "measured" if count >= MINIMUM_ITEMS else ("insufficient" if count else "not_measured"),
        "items": len(items),
        "judged_items": len(judged),
        "judge_errors": len(items) - len(judged),
        "labelled_items": count,
        "reviewers": len(reviewers),
        "minimum_items": MINIMUM_ITEMS,
        "positive_class": "fail",
        "metrics": None,
        "intervals": {},
        "disagreements": disagreements,
        "points": [{"human": h, "judge": j} for h, j in zip(human_scores, judge_scores, strict=True)],
        "limitations": [],
    }
    if count:
        report["metrics"] = {**_binary(human, judge), "spearman": spearman(human_scores, judge_scores)}
        for name in ("agreement_rate", "cohens_kappa"):

            def statistic(index: Any, key: str = name) -> float:
                value = _binary([human[i] for i in index], [judge[i] for i in index])[key]
                return float("nan") if value is None else value

            interval = bootstrap_ci(count, statistic)
            report["intervals"][name] = list(interval) if interval else None
    if not count:
        report["limitations"].append("No human labels have been collected, so agreement is not measured.")
    elif count < MINIMUM_ITEMS:
        report["limitations"].append(f"Only {count} items are labelled; at least {MINIMUM_ITEMS} are needed.")
    if count:
        report["limitations"].append("TraceEval cannot check whether a reviewer used an AI assistant.")
    if len(reviewers) == 1:
        report["limitations"].append("There is one reviewer, so human-to-human agreement is unknown.")
    if len(reviewers) >= 2:
        report["human_agreement"] = _between_reviewers(by_item, reviewers)
    return report


def _between_reviewers(by_item: dict[str, list[dict[str, Any]]], reviewers: list[str]) -> list[dict[str, Any]]:
    results = []
    for index, first in enumerate(reviewers):
        for second in reviewers[index + 1 :]:
            left, right = [], []
            for votes in by_item.values():
                named = {v["reviewer"]: v["passed"] for v in votes}
                if first in named and second in named:
                    left.append(int(named[first]))
                    right.append(int(named[second]))
            results.append(
                {
                    "reviewers": [first, second],
                    "items": len(left),
                    "agreement_rate": sum(a == b for a, b in zip(left, right, strict=True)) / len(left)
                    if left
                    else None,
                    "cohens_kappa": cohens_kappa(left, right),
                }
            )
    return results
