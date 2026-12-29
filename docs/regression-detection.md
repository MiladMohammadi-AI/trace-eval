# How to detect prompt regressions

A regression is a drop in quality after a change. TraceEval runs both versions on
the same cases and compares them case by case.

```bash
traceeval compare out/baseline.json out/candidate.json -o out/comparison.md
```

## Outcomes

| Outcome | Meaning |
|---|---|
| Improvement | Better, and the interval excludes no change |
| Acceptable variation | Within the tolerance |
| Warning | Beyond the warning level, but within the limit |
| Regression | Beyond the limit, and the interval excludes no change |
| Insufficient evidence | Beyond the limit without enough support, too few cases, or missing data |
| Invalid comparison | The runs did not measure the same thing |

```mermaid
flowchart TD
    A[Two runs] --> B{Same dataset, split,<br>cases, evaluators and engine?}
    B -- no --> I[Invalid comparison]
    B -- yes --> C{Enough paired cases?}
    C -- no --> N[Insufficient evidence]
    C -- yes --> D{Worse than the limit?}
    D -- yes --> E{Interval excludes<br>no change?}
    E -- yes --> R[Regression]
    E -- no --> N
    D -- no --> F{Worse than the<br>warning level?}
    F -- yes --> W[Warning]
    F -- no --> G{Better, and interval<br>excludes no change?}
    G -- yes --> P[Improvement]
    G -- no --> O[Acceptable variation]
```

## Why "insufficient evidence" exists

If 11 of 12 cases passed before and 9 of 12 pass now, success fell by 17 points.
That looks bad, but two cases can change by chance. TraceEval reports the drop
and says the evidence is weak. By default a [gate](quality-gates.md) still fails,
because an unclear result should not pass silently. Add cases to get a clear answer.

## Statistics

- Differences are paired by case. Repeats of a case are averaged first.
- Intervals are 95% percentile bootstrap intervals from 4,000 resamples with a fixed seed.
- The exact McNemar test compares passed and failed cases.
- Several metrics are tested without correction for multiple comparisons. Decide in advance which metrics matter.

An interval describes uncertainty about cases like the ones in your dataset. It
does not guarantee behaviour on different requests.

## When latency is not compared

Latency changes under 10 ms count as noise, even if they are large in percent.

Latency is marked invalid if the machines differ, or if more than two thirds of
the time was spent waiting for a busy model server. Time the model itself spent
computing is compared separately when the provider reports it.
