# Human annotation

People label answers so that the LLM judge can be checked. TraceEval never creates labels.

## Label the prepared answers

```bash
python scripts/start_review.py
```

Open <http://127.0.0.1:8321/annotate> and enter your name or initials. There are 24
answers from the calibration split. Labels are saved in `data/review-human.db` after each
answer, so you can stop and continue later.

Label before you read the [failure analysis](LLM_JUDGE_FAILURE_ANALYSIS.md) or the recorded results.

## The four questions

| Question | How to decide |
|---|---|
| **1. Is the content correct?** | Compare with the source material only. Yes, if every statement is supported and every part of the question is answered. If the sources have no answer, correct content says so. |
| **2. Does it follow the answer rules?** | One to three short sentences. A source ID in square brackets for each statement. If the sources have no answer, exactly "I could not find this in the handbook." |
| **3. Overall score** | Your view of the whole answer, from 1 (fails completely) to 5 (meets it fully). |
| **4. Would you accept it?** | Imagine it is your company's assistant. You decide how much a broken rule matters. |

Questions 1 and 2 separate quality from rule-following. Question 4 is compared with
the judge's verdict.

## Keeping labels honest

- **The judge stays hidden** until you have labelled every answer and pressed *Finish*. The server does not send its results before that, also not on the run and calibration pages.
- **Finished labels are locked**, so nobody can adjust them to the judge.
- Answers are mixed, and the agent version is not shown.
- Only output from a real language model is offered, never fixture output.
- Each label stores the reviewer, reason, rubric version, time and source.

These controls cover the dashboard. The recorded files in the repository contain the
judge's scores, and a reviewer who opens them is no longer blind. A reviewer name is
a statement, not proof of identity.

## Known bias in the first review

The first reviewer is the project's maintainer, who was not fully blind. Before
labelling, they had been told that:

- the judge accepted 21 of 24 answers that broke a rule, most of them answers without citations;
- the judge rejected the correct refusals;
- the friendlier prompt was the one that lost the citations.

They had not been shown the judge's verdict for individual answers on the page. Knowing the
totals can still push labels in either direction: stricter on missing citations, or more
forgiving to avoid that. The size of this effect cannot be measured with one reviewer.

During the first attempt, 24 labels were entered under the name "Claude AI", about one per second. They
are kept in `results/ai-reviewer-labels.json` as AI labels and are **not used as human labels**.
The reviewer then started again on an empty page. In between, they had seen the aggregate held-out results, and
the first page could show the judge's verdicts.

The labels are one informed person's judgement. They are **not a human consensus**, and
agreement between people is unknown. An independent second reviewer would be the best next step.

## Export the labels

```bash
python scripts/export_labels.py "Your Name"
```

This copies a finished review to `results/human-labels.json` with a checksum and the
bias note above. The script stops instead of overwriting labels that differ.

## How many labels

Agreement counts as measured from 20 labelled answers. That is a minimum for a first
look, and the intervals will be wide. A second reviewer is worth more than a few extra
answers, because it shows how often people agree with each other.
