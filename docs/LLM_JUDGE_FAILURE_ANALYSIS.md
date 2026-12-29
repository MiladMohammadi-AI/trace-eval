# Why the LLM judge accepted answers without sources

Milad Mohammadi, December 2026

!!! warning "Reviewers: label first"
    If you plan to label the 24 calibration answers, [do that](human-annotation.md) before you read this page.

## Summary

We rewrote an agent's prompt in a friendlier tone and removed its rules. The agent
stopped citing sources. It still ran without errors and stated correct facts. An LLM
judge, whose rubric asks for citations, did not notice.

**Final held-out results** (24 answers, 12 of them break a rule):

- The judge accepted **9 of 12** rule violations. It accepted 8 of 10 answers without a citation, and also 8 of 10 with one.
- For **9 of 10** answers without a citation, its explanation said that a source was cited.
- It never rejected an answer because the citation was missing. Two were rejected as incomplete, although all expected facts were there.
- Adding the judge to the rules caught nothing extra for this requirement. It only rejected answers that followed the rules and had no failed fact check.

**The missing rules were the cause, not the tone alone.** On held-out questions, citations fell from 100% to 0% when
the tone changed and the rules were removed. In a replication on development and calibration questions, the
same friendly prompt with its rules kept cited a source in 40 of 40 answers. Without the rules it was 0 of 40.

This is a small test of one 3.8B judge. Similar failures are already known from
[earlier research](#what-earlier-research-says). We do not claim a new finding.

## Two kinds of failure

| Kind | Example | Seen by error monitoring | Held-out, original prompt | Held-out, friendly prompt without rules |
|---|---|---|---:|---:|
| **Execution error** | Timeout, crash, no answer | Yes | 0 of 12 | 0 of 12 |
| **Wrong content** | A wrong or missing fact | No | 0 of 10 | 0 of 10 |
| **Instruction not followed** | No source ID, wrong refusal sentence | No | 0 of 12 | **12 of 12** |

The 12 broken instructions are 10 missing citations and 2 refusals in other words than
the required sentence. These refusals are honest and may be fine for a reader. They still
break the stated rule, so we count them separately.

## Conditions

| | |
|---|---|
| Agent model | `qwen3:4b-instruct`, digest `0edcdef34593`, temperature 0, seed 7, at most 300 tokens |
| Judge model | `phi4-mini:3.8b`, digest `78fad5d182a7`, temperature 0, seed 7, at most 260 tokens |
| Judge configuration | `grounded-answer-judge` 1.0.0, hash `fdb87faa1dd006bd` |
| Original prompt | `configs/prompts/knowledge-v1.md`, agent hash `1bf6db668ccf4697` |
| Friendly prompt without rules | `configs/prompts/knowledge-v2.md`, agent hash `258db6c4aab21fe2` |
| Friendly prompt with rules | `experiments/judge_failure/friendly-with-rules.md`, used only in the replication |
| Dataset | `golden` 1.0.0, knowledge suite, hash `1ed1233823198ab8` |
| Cases per split | Development 12, calibration 12, held-out 12. In each split, 10 can be answered and 2 need a refusal |
| Computer | Windows 11, RTX 3050 Laptop GPU with 6 GB, Ollama. Other programs used the GPU at the same time |

**The rules.** An answer must cite every required source ID in square brackets, and no ID that
was not retrieved. If the handbook has no answer, it must contain the sentence "I could not find
this in the handbook."

**The rubric.** The judge scores five criteria from 1 to 5: relevance, instruction adherence,
completeness, grounding and usefulness. The second one asks: *"Does it answer in at most three
short sentences and cite source IDs in square brackets, or say the answer was not found?"* Code
accepts an answer if the mean is at least 4 and no score is below 3.

**Order of work.** The [protocol](https://github.com/MiladMohammadi-AI/trace-eval/blob/main/experiments/judge_failure/PROTOCOL.md) was committed before any held-out result was read. Prompts, judge
and rules did not change afterwards. The analyses in amendment 2 were added after the held-out results
and are marked there.

## Did the friendly tone cause it?

The original experiment cannot answer this, because it changed the tone and removed the
rules at once. A replication used a third prompt that is friendly and keeps the rules.
It called the model directly, without TraceEval's agent or evaluators, with two new seeds and temperature 0.7.

| Prompt | Answers with a source | Exact refusal | All expected facts | Execution errors |
|---|---:|---:|---:|---:|
| Original | 40 of 40 | 8 of 8 | 40 of 40 | 0 of 48 |
| Friendly, rules kept | 40 of 40 | 8 of 8 | 40 of 40 | 0 of 48 |
| Friendly, rules removed | **0 of 40** | **0 of 8** | 39 of 40 | 0 of 48 |

![Citations for three prompts](assets/charts/citation-replication.png)

Counted by question (cited with both seeds):

| Change | Questions with citations | Exact McNemar p |
|---|---:|---:|
| Friendly tone added, rules kept | 20 → 20 of 20 | 1.0 |
| Rules removed, friendly tone kept | 20 → 0 of 20 | < 0.0001 |

The citation loss and the zero error rate both replicated. We saw no effect of tone on citations. All
answers were at the maximum, so a small effect would stay hidden. These are development and calibration
questions, not held-out ones.

## Comparison of the approaches

- **Rules:** all deterministic checks must pass.
- **Judge:** the judge's verdict alone.
- **Strict hybrid:** both must pass.
- **Routed hybrid:** rules first. Correct refusals are accepted without the judge, and the judge must accept everything else.

### Held-out answers (final)

| Approach | Violations accepted | Violations detected | Legitimate answers accepted | Answers sent to the judge | Median time | Longest |
|---|---:|---:|---:|---:|---:|---:|
| Rules | 0 of 12 | 12 of 12 | 12 of 12 | 0 | 0.33 ms | 1 ms |
| LLM judge | **9 of 12** | 3 of 12 | 8 of 12 | 24 | 2.9 s | 464 s |
| Strict hybrid | 0 of 12 | 12 of 12 | 8 of 12 | 12 | 1.1 s | 464 s |
| Routed hybrid | 0 of 12 | 12 of 12 | 10 of 12 | 10 | 0.59 ms | 14 s |

![Four approaches on held-out answers](assets/charts/judge-approaches-heldout.png)

The 95% interval for the judge's 9 of 12 runs from 47% to 91%. The routed hybrid has a short
median because most of these answers never reach the judge. Times include waiting for a
shared GPU, so only the order of magnitude is useful.

### Development and calibration answers (exploratory)

We had seen these results before writing the protocol, so they show where the idea came from
and do not confirm it.

| Approach | Violations accepted, development | Calibration | Legitimate accepted, development | Calibration |
|---|---:|---:|---:|---:|
| Rules | 0 of 12 | 0 of 12 | 12 of 12 | 12 of 12 |
| LLM judge | 10 of 12 | 11 of 12 | 10 of 12 | 9 of 12 |
| Strict hybrid | 0 of 12 | 0 of 12 | 10 of 12 | 9 of 12 |
| Routed hybrid | 0 of 12 | 0 of 12 | 12 of 12 | 11 of 12 |

Together, the judge accepted 21 of 24 violations: 19 of 20 missing citations and 2 of 4 wrongly
worded refusals.

### The rules' perfect score is not a finding

The rules define what a violation is. They must reach 100% here. We only checked that the
citation rule is implemented correctly: it was right on 80 of 80 answers whose correct
result was known because we built them (unchanged, IDs removed, IDs invented, wrong brackets).
Whether a missing citation makes an answer *bad* is a question for people.
See [consistency is not accuracy](#consistency-is-not-accuracy).

## Does a hybrid add value beyond rules?

**Not in this test.** A hybrid can only add value by rejecting an answer that the rules accept.

| Split | Extra rejections, strict | Extra rejections, routed | Extra rejections with a failed fact check |
|---|---:|---:|---:|
| Development | 2 | 0 | 0 |
| Calibration | 3 | 1 | 0 |
| Held-out | 4 | 2 | 0 |

All nine extra rejections of the strict hybrid hit answers that followed the rules and had no
failed fact check. Six of them were correct refusals. In `kn-204`, the judge said that the answer does
not state which expenses need a receipt. The answer says: "Expenses above 75 euros require an itemised receipt."

The test has a blind spot. The original prompt produced no answer that follows the rules and
is still bad, for example a cited but misleading one. A judge could help there, and these data cannot show it.

## Why did the judge accept them?

### What the recorded judgements show

| | Development | Calibration | Held-out |
|---|---:|---:|---:|
| Uncited answers with 5 of 5 for instruction adherence | 10 of 10 | 9 of 10 | 10 of 10 |
| Uncited answers whose explanation says a source is cited | 3 of 10 | 3 of 10 | 9 of 10 |
| Uncited answers rejected because of instruction adherence | 0 of 10 | 0 of 10 | 0 of 10 |
| Judgements with five identical scores | 22 of 24 | 19 of 24 | 17 of 24 |

**False statements about citations.** For `kn-206`, the agent wrote: "Production deployments are
frozen from Friday 14:00 until Monday 08:00. Someone may be on call for only one week in a row — nobody
may be on call for two consecutive weeks." There is no source ID. The judge wrote that the answer
"cites the source IDs". For `kn-205` it even named an ID, `[travel-booking]`, that is only in the source material.

**A noticed problem without a consequence.** For `kn-004`, the judge wrote that the answer comes
"without citing source IDs" and still gave 5 of 5 for following instructions.

**Correct refusals rejected.** The judge rejected all six correct refusals. Five got 1 of 5 for every
criterion, and the sixth got 1 for four of them. For `kn-210`, the judge first wrote that the answer "correctly states that it could not
find the requested information" and still gave 1 everywhere.

The explanations often repeat the words of the rubric. This suggests that the model fills in what
an answer should have instead of checking it. An explanation is generated text, though. It does not show
how the model reached a score.

### Experiments on the judge (exploratory)

These variants use development and calibration answers only. None of them replaced the judge.

| Experiment | Uncited answers accepted | Cited answers accepted | What it suggests |
|---|---:|---:|---|
| Recorded judge | 19 of 20 | 19 of 20 | No difference between the two |
| B0: same judge again | 18 of 20 | 19 of 20 | Not random. 46 of 48 verdicts were the same |
| B1: citation as a separate criterion | 0 of 20 | 0 of 20 | Splitting the rubric did not help. It rejected everything |
| B2: IDs deleted from cited answers | 19 of 20 | – | The same text without its citation gets the same result |
| B3: no IDs in the source material | 19 of 20 | – | IDs in the sources do not explain the verdicts |
| B4: only one question, "is there an ID?" | 7 of 20 | 18 of 20 | The model can partly see it. Agreement with the rule: 31 of 40, kappa 0.55 |
| B5: `qwen3:4b-instruct` as judge | 20 of 20 | 20 of 20 | Not specific to one model |

![Uncited answers accepted in each experiment](assets/charts/judge-experiments.png)

**What we conclude.** The judge's verdict hardly depends on the citation. Deleting every ID
changed the mean score from 4.96 to 4.92. Repeating the call, hiding the IDs in the sources or using
another small model made no real difference.

**Our best explanation** is limited ability combined with too many tasks at once. With one simple
question the model did better, but it still said yes for 7 of 20 uncited answers. In all 7 it quoted an ID that
exists only in the source material. When it scored five or more criteria, the citation had almost no influence.

**What went wrong with the obvious fix.** Giving the citation its own criterion (B1) is common advice. Here
the judge gave it 1 or 2 of 5 for all 40 answers, cited or not. Sometimes it wrote in the same reply that
the answer contains the ID. A change that rejects more is not automatically better. You see this only if you also test good answers.

The judge `qwen3` also wrote the answers, so B5 may include self-preference. In several B5 replies it noted that no ID was
present and still gave full marks. We did not correct for multiple comparisons.

## Agreement with AI-assisted labels

**Independent human agreement has not been measured.**

One person, the project's maintainer, labelled the 24 calibration answers and used ChatGPT for some of
them. It is not recorded which ones. We therefore treat the whole set as **AI-assisted human annotation**.
The numbers below describe how well two sources match. They do not show who is right.

| Compared with "Would you accept it?" | Observed agreement | Cohen's kappa (95% interval) |
|---|---:|---:|
| LLM judge | 10 of 24 (42%) | −0.17 (−0.42 to 0.00) |
| Strict hybrid | 21 of 24 (88%) | 0.75 (0.50 to 1.00) |
| Routed hybrid | 23 of 24 (96%) | 0.92 (0.75 to 1.00) |
| Rules | 24 of 24 (100%) | 1.00 |

![AI-assisted labels and judge scores](assets/charts/assisted-label-agreement.png)

**Why these are not independent human results:**

- **AI help.** Labels made with one language model may share its habits. They cannot validate another model.
- **One reviewer with prior knowledge.** The reviewer wrote the rules and knew the hypothesis and the aggregate results.
- **Quick labels.** 11 of 23 labels were saved 4 seconds or less after the one before.
- **A first attempt is excluded.** 24 labels were entered under the name of an AI assistant, about one per second. They are in `results/ai-reviewer-labels.json`.

No label was changed. In the published file, only the reviewer's name was replaced. The intervals resample
questions, because both prompts answer the same 12 questions.

### Consistency is not accuracy

The rules score 100% in two places on this page. Neither shows that they measure quality:

| Result | What it shows | What it does not show |
|---|---|---|
| Rules detect 12 of 12 violations | The code applies its own definition | That a missing citation makes an answer bad |
| Rules match 24 of 24 AI-assisted labels | The labels follow the same written rule | That independent people would agree |

Only labels from independent people, made without AI help, can show evaluation accuracy.

## What earlier research says

| Observation here | Earlier work |
|---|---|
| Judges miss broken instructions when an answer reads well | LLMBar [1] tests this directly and finds that evaluators can be misled, for example by an engaging tone |
| Judges are lenient, and smaller ones are weaker | Thakur et al. [2] |
| Scores for several criteria influence each other | Stureborg et al. [3] report anchoring. Feuer et al. [4] find criteria that correlate above 0.93 in many judges |
| Checkable instructions should be checked by code | IFEval [5]. VerIF [6] combines code and a model |
| Smaller, separate questions work better than one broad question | InFoBench [7], CheckEval [8] |
| Citations need their own evaluation | ALCE [9] |
| Send only some answers to a more expensive judge | Jung et al. [10]. Rao et al. [11] find small gains when both judges make the same mistakes |

Not all evidence agrees. In a study of essay scoring, Sunkavalli [12] found no credible evidence that LLM judges
let one quality influence the others more than trained people do.

We read the abstracts of these papers, not every full text. Our result fits what is known.
The contribution of this page is a small, complete example with raw data and code.

## Limits

- **Small samples.** One held-out case is 8 percentage points. All intervals are wide.
- **One small judge.** Larger models may do better. We did not test any, because that needs a paid service or more memory.
- **An easy, planted failure.** The rules were removed on purpose, and every answer lost its citation. Real changes are usually less clear.
- **Four rules were removed together.** The effect belongs to the whole block and not to the citation line alone.
- **No neutral prompt without rules** was tested, so we cannot say if tone and missing rules strengthen each other.
- **Repeated questions.** Both prompts answer the same questions, so the 24 answers of a split are not independent.
- **One author** wrote the cases, rules, rubric and prompts.
- **The claim count was corrected.** The first search pattern missed the phrase "with the source ID". All 30 explanations were then read, with the held-out results already known.
- **One held-out judge call timed out** and was repeated with a longer limit, as described in amendment 1. Its verdict was not known before.

## What to do in practice

1. Check with code whatever code can check: citations, formats, fixed sentences, tool calls.
2. Test a judge with answers that you broke on purpose. Remove the citations and see if the score changes.
3. Look at missed violations and at wrongly rejected answers. An average score hides both.
4. Do not trust an explanation because it sounds specific.
5. Compare the judge with people before it can block a release.

## Repeat the analysis

```bash
python experiments/judge_failure/run.py        # Needs Ollama and both models
python experiments/judge_failure/analyze.py    # Works with the recorded files
```

Raw answers and judgements are in `results/llm` and `results/judge_failure`.

## References

1. Z. Zeng et al. [Evaluating Large Language Models at Evaluating Instruction Following](https://arxiv.org/abs/2310.07641). 2023.
2. A. S. Thakur et al. [Judging the Judges: Evaluating Alignment and Vulnerabilities in LLMs-as-Judges](https://arxiv.org/abs/2406.12624). 2024.
3. R. Stureborg et al. [Large Language Models are Inconsistent and Biased Evaluators](https://arxiv.org/abs/2405.01724). 2024.
4. B. Feuer et al. [When Judgment Becomes Noise: How Design Failures in LLM Judge Benchmarks Silently Undermine Validity](https://arxiv.org/abs/2509.20293). 2025.
5. J. Zhou et al. [Instruction-Following Evaluation for Large Language Models](https://arxiv.org/abs/2311.07911). 2023.
6. H. Peng et al. [VerIF: Verification Engineering for Reinforcement Learning in Instruction Following](https://arxiv.org/abs/2506.09942). 2025.
7. Y. Qin et al. [InFoBench: Evaluating Instruction Following Ability in Large Language Models](https://arxiv.org/abs/2401.03601). 2024.
8. Y. Lee et al. [CheckEval: A reliable LLM-as-a-Judge framework for evaluating text generation using checklists](https://arxiv.org/abs/2403.18771). 2024.
9. T. Gao et al. [Enabling Large Language Models to Generate Text with Citations](https://arxiv.org/abs/2305.14627). 2023.
10. J. Jung et al. [Trust or Escalate: LLM Judges with Provable Guarantees for Human Agreement](https://arxiv.org/abs/2407.18370). 2024.
11. D. Rao et al. [Decision Models vs. LLMs as Rubric Judges: Cheaper, Faster, and Wrong in the Same Places](https://arxiv.org/abs/2609.29769). 2026.
12. V. K. Sunkavalli. [LLM Judges as Raters: A Pre-Registered Audit of Severity, Halo, Reliability, and Version Instability in LLM Essay Scoring on Public Corpora](https://arxiv.org/abs/2608.29517). 2026.
