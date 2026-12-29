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
