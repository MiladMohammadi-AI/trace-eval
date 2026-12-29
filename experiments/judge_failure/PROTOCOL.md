# Protocol: why did the judge accept uncited answers?

Committed before any held-out answer or result had been read, and before any experiment below was run.
The development and calibration results of the original runs were already known.

## Frozen

- Agent prompts `knowledge-v1` and `knowledge-v2`, judge `grounded-answer-judge` 1.0.0 (hash `fdb87faa1dd006bd`), evaluators, dataset 1.0.0.
- Held-out answers are generated and judged once with this configuration. No configuration is chosen or changed because of them.
- Diagnostic judge variants run only on development and calibration answers. None of them replaces the judge.

## Reference standard

The task states two checkable rules: cite the source ID in square brackets, or reply with one exact
sentence if the handbook has no answer. A **violation** is an answer that breaks its rule.

The deterministic evaluator implements the same rules. Its detection rate against this
standard is therefore 100% by definition and is **not evidence that it is a good
measure of quality**. Only human labels can show that.

## Approaches compared on the same answers

1. **Rules:** every deterministic check passes.
2. **Judge:** the judge's own verdict.
3. **Strict hybrid:** rules and judge must both pass.
4. **Routed hybrid:** rules decide first. If they fail, reject. If the correct answer is a refusal, accept. Otherwise the judge must also pass.

The routed hybrid was designed after seeing that the judge rejects correct refusals in
the development and calibration splits. The held-out split is its first real test.

Measures: incorrect acceptance (violations accepted), detection (violations rejected), legitimate
answers accepted (compliant answers with correct facts), and evaluation time.

## Experiments

| ID | Question | Method | Answers |
|---|---|---|---:|
| A | Does the citation loss replicate, and is tone or the missing rule the cause? | Separate client, prompts read from file, new seeds 101 and 202, temperature 0.7. Prompts: grounded, friendly, friendly with rules | 144 new |
| B0 | Is the judge stable? | Judge the same answers again | 48 |
| B1 | Is a bundled criterion the cause? | Split "instruction adherence" into citation, length and refusal criteria | 48 |
| B2 | Does the judge react to citations at all? | Remove the IDs from compliant answers and change nothing else | 20 |
| B3 | Does the judge confuse IDs in the source material with citations in the answer? | Remove IDs from the source material | 20 |
| B4 | Can the model see a citation if this is the only question? | One yes or no question | 40 |
| B5 | Is it specific to this model? | Same rubric with `qwen3:4b-instruct` | 48 |

`qwen3` also wrote the answers, so B5 may contain self-preference.
Experiments B are exploratory. Samples are small, and no correction for multiple comparisons is made.

## Amendment 1, before any held-out result was read

Other programs on the computer use the same GPU and model server. One held-out judge call
ran into the 300 second limit. A timeout contains no verdict, so calls that failed this way are
repeated with `retry_timeouts.py` and a longer limit. Prompt, model, seed and rubric stay the
same. Answers and valid judgements are never repeated.

## Amendment 2, after the held-out results, before experiment A or B results or any human label was read

Nothing above changes: same prompts, judge, evaluators, experiments and approaches. These analyses are added.

- **Splits:** development, calibration and held-out results are shown separately. The pooled development and calibration table stays, marked as exploratory.
- **Tone or rules:** experiment A has three prompts. *Grounded* against *friendly with rules* shows the effect of tone while the rules are kept. *Friendly with rules* against *friendly* shows the effect of removing the rules while the tone is kept. The unit is the question (cited with both seeds or not), tested with exact McNemar. There is no neutral prompt without rules, so an interaction of the two cannot be measured. All four rules were removed together, so the effect belongs to the block and not to the citation line alone.
- **False citation claims:** uncited answers whose explanation says that the answer cites a source. The search pattern missed "with the source ID", which was found by reading all 30 explanations. The pattern was corrected after the held-out results were known, so this count is descriptive.
- **Reasons for rejection:** for each rejected violation, which criteria were scored below 3.
- **Value of a hybrid beyond rules:** only answers that the rules accept and the hybrid rejects can show it. They are listed and compared with the fact check, and with human labels where they exist.
- **Human labels (24 calibration answers, one reviewer):** the main measure is agreement and Cohen's kappa between "Would you accept it?" and the judge's verdict. "Fail" is the positive class for precision and recall. Secondary: the same for each approach, "follows the rules" against the deterministic rules, and "content is correct" against the fact check. The 24 answers come from 12 questions, so intervals resample questions. Undefined values are reported as undefined.
- **Reviewer bias:** the reviewer knew the aggregate judge results before labelling (see `docs/human-annotation.md`). One informed reviewer is not a human consensus.
- Exported labels are never edited or overwritten.

## Amendment 3, after the labels were read

The reviewer stated that ChatGPT helped with some of the 24 labels. It is not recorded which. The analysis planned as
"human labels" is therefore reported as agreement with **AI-assisted labels**, and independent human agreement
as not measured. Calculations and labels did not change. Reviewer names were replaced in the published files.
