"""Statistics used for comparison and calibration."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from typing import Any

import numpy as np

SEED = 20261229
RESAMPLES = 4000


def bootstrap_ci(
    count: int, statistic: Callable[[np.ndarray[Any, Any]], float], *, level: float = 0.95
) -> tuple[float, float] | None:
    """Percentile interval for a statistic of resampled indices. ``None`` if undefined."""
    if count < 2:
        return None
    rng = np.random.default_rng(SEED)
    values = [statistic(rng.integers(0, count, count)) for _ in range(RESAMPLES)]
    finite = [v for v in values if math.isfinite(v)]
    if len(finite) < RESAMPLES * 0.9:
        return None
    tail = (1 - level) / 2 * 100
    low, high = np.percentile(finite, [tail, 100 - tail])
    return float(low), float(high)


def paired_mean_ci(differences: Sequence[float]) -> tuple[float, float] | None:
    data = np.asarray(differences, dtype=float)
    return bootstrap_ci(len(data), lambda i: float(data[i].mean()))


def paired_quantile_ci(
    baseline: Sequence[float], candidate: Sequence[float], quantile: float
) -> tuple[float, float] | None:
    left, right = np.asarray(baseline, dtype=float), np.asarray(candidate, dtype=float)
    return bootstrap_ci(len(left), lambda i: float(np.quantile(right[i], quantile) - np.quantile(left[i], quantile)))


def mcnemar_exact(baseline: Sequence[bool], candidate: Sequence[bool]) -> dict[str, float | int]:
    """Two-sided exact McNemar test on paired pass/fail results."""
    lost = sum(b and not c for b, c in zip(baseline, candidate, strict=True))
    gained = sum(c and not b for b, c in zip(baseline, candidate, strict=True))
    n = lost + gained
    if n == 0:
        return {"lost": 0, "gained": 0, "p_value": 1.0}
    tail = sum(math.comb(n, k) for k in range(min(lost, gained) + 1)) / 2**n
    return {"lost": lost, "gained": gained, "p_value": min(1.0, 2 * tail)}


def cohens_kappa(first: Sequence[int], second: Sequence[int], *, quadratic: bool = False) -> float | None:
    """Cohen's kappa; ``None`` when chance agreement is total and kappa is undefined."""
    if len(first) != len(second):
        raise ValueError("ratings must have equal length")
    if not first:
        return None
    labels = sorted(set(first) | set(second))
    position = {label: i for i, label in enumerate(labels)}
    observed = np.zeros((len(labels), len(labels)))
    for a, b in zip(first, second, strict=True):
        observed[position[a], position[b]] += 1
    observed /= len(first)
    expected = np.outer(observed.sum(1), observed.sum(0))
    values = np.asarray(labels, dtype=float)
    weights = (values[:, None] - values[None, :]) ** 2 if quadratic else 1 - np.eye(len(labels))
    chance = float((weights * expected).sum())
    return None if chance < 1e-12 else 1 - float((weights * observed).sum()) / chance


def _ranks(values: Sequence[float]) -> np.ndarray[Any, Any]:
    data = np.asarray(values, dtype=float)
    order = np.sort(data)
    return (np.searchsorted(order, data, "left") + np.searchsorted(order, data, "right") + 1) / 2


def spearman(first: Sequence[float], second: Sequence[float]) -> float | None:
    if len(first) < 3 or len(set(first)) < 2 or len(set(second)) < 2:
        return None
    return float(np.corrcoef(_ranks(first), _ranks(second))[0, 1])


def quantile(values: Sequence[float], q: float) -> float | None:
    return float(np.quantile(np.asarray(values, dtype=float), q)) if values else None
