"""Compare exported human labels with the judge, the rules and the hybrids. Labels are only read.

Used by analyze.py. The measures are defined in PROTOCOL.md, amendment 2.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np

from traceeval.stats import bootstrap_ci, cohens_kappa


def agreement(human: Sequence[bool], other: Sequence[bool], groups: Sequence[str]) -> dict[str, Any]:
    """Agreement with "fail" as the positive class. Intervals resample whole groups (questions)."""
    h, o = np.array(human, dtype=int), np.array(other, dtype=int)
    names = sorted(set(groups))
    members = [np.flatnonzero(np.array(groups) == name) for name in names]

    def measures(index: Any) -> dict[str, float | None]:
        a, b = h[index], o[index]
        both = int(((a == 0) & (b == 0)).sum())
        bad, flagged = int((a == 0).sum()), int((b == 0).sum())
        return {
            "agreement": float((a == b).mean()),
            "kappa": cohens_kappa(a.tolist(), b.tolist()),
            "precision": both / flagged if flagged else None,
            "recall": both / bad if bad else None,
        }

    def interval(key: str) -> tuple[float, float] | None:
        def statistic(chosen: Any) -> float:
            value = measures(np.concatenate([members[i] for i in chosen]))[key]
            return float("nan") if value is None else value

        return bootstrap_ci(len(names), statistic)

    result: dict[str, Any] = measures(np.arange(len(h)))
    intervals = {key: interval(key) for key in ("agreement", "kappa")}
    counts = {
        "both_accept": int(((h == 1) & (o == 1)).sum()),
        "only_human_accepts": int(((h == 1) & (o == 0)).sum()),
        "only_other_accepts": int(((h == 0) & (o == 1)).sum()),
        "both_reject": int(((h == 0) & (o == 0)).sum()),
    }
    return {**result, "intervals": intervals, "counts": counts, "items": len(h)}


def show(value: float | None, limits: tuple[float, float] | None = None) -> str:
    if value is None:
        return "undefined"
    return f"{value:.2f}" + (f" ({limits[0]:.2f} to {limits[1]:.2f})" if limits else "")


def table(rows: list[tuple[str, dict[str, Any]]]) -> list[str]:
    lines = [
        "| Compared with the reviewer | Agreement | Cohen's kappa | Precision (fail) | Recall (fail) "
        "| Both accept | Only reviewer accepts | Only the other accepts | Both reject |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, r in rows:
        cells = [
            show(r["agreement"], r["intervals"]["agreement"]),
            show(r["kappa"], r["intervals"]["kappa"]),
            show(r["precision"]),
            show(r["recall"]),
            *[str(n) for n in r["counts"].values()],
        ]
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    return [*lines, ""]
