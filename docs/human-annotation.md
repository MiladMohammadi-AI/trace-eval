# Human annotation

People label answers so that the LLM judge can be checked. TraceEval never creates labels.
Decide on your own, **without an AI assistant**. Otherwise you compare one model with another.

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

## Provenance of the published labels

`results/ai-assisted-labels.json` holds 24 labels by the project's maintainer. They are **AI-assisted
human annotation**, not independent human evaluation:

- The reviewer used ChatGPT for some labels. It is not recorded which, so the whole set is classified this way.
- The reviewer wrote the rules and had been told the aggregate results before labelling: the judge accepted 21 of 24 violations and rejected the correct refusals.
- 11 of 23 labels were saved 4 seconds or less after the one before.

An earlier attempt was entered under the name of an AI assistant, about one label per second. It is kept in
`results/ai-reviewer-labels.json` and never counted as human. After that attempt, the first page could show the judge's
verdicts. The second attempt started on an empty page.

No score, answer or reason was changed. Reviewer names were replaced in the published files. The originals stay
on the maintainer's computer, and `labels_sha256` is the checksum of the original labels.

## Export the labels

```bash
python scripts/export_labels.py "Your Name" independent     # or: ai-assisted
```

Independent labels go to `results/human-labels.json`, assisted ones to `results/ai-assisted-labels.json`.
The script replaces the name and stops instead of overwriting labels that differ. TraceEval cannot
check whether a reviewer used an AI assistant. It depends on an honest answer.

## How many labels

Agreement counts as measured from 20 labelled answers. That is a minimum for a first
look, and the intervals will be wide. A second reviewer is worth more than a few extra
answers, because it shows how often people agree with each other.
