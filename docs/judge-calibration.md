# How to calibrate an LLM judge against human labels

Calibration answers one question: when the judge says an answer is bad, would a
person agree?

!!! warning "Status"
    The included judge has not been calibrated against independent human labels. It accepted 9 of 12
    held-out rule violations. Do not use it in a required gate. The published labels are AI-assisted, see the
    [failure analysis](LLM_JUDGE_FAILURE_ANALYSIS.md#agreement-with-ai-assisted-labels).

## Steps

1. [Collect labels](human-annotation.md) on the calibration split. The judge stays hidden until the review is finished.
2. Open **Judge calibration** and read the metrics and disagreements.
3. If agreement is low, improve the rubric. Save it as a new judge version, judge again, and collect new labels.
4. Keep the held-out split out of this process.

## Metrics

"Bad answer" is the positive class, because finding bad answers is the judge's job.

| Metric | Meaning |
|---|---|
| Agreement rate | Share of answers with the same verdict |
| Cohen's kappa | Agreement beyond what chance would give. 0 is chance, 1 is perfect. |
| Precision | Of the answers the judge failed, the share people also failed |
| Recall | Of the answers people failed, the share the judge found |
| F1 | Combines precision and recall |
| Spearman correlation | Whether scores rise and fall together |

**Why kappa matters.** If 95% of answers are good, a judge that passes everything
agrees with people 95% of the time and finds nothing. Its kappa is 0.

Agreement rate and kappa have 95% bootstrap intervals. When several reviewers
label an answer, the majority counts, and evenly split answers are left out.
Undefined values are shown as undefined, not as zero.
