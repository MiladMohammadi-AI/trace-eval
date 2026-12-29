# LLM judges

A judge is a language model that scores another model's answer against a rubric.
Use it for properties a rule cannot check, and treat its scores as estimates.

```bash
traceeval run -a configs/agents/knowledge-llm-baseline.yaml --judge configs/judges/grounded-answer.yaml
traceeval evaluate out/run.json --judge configs/judges/grounded-answer.yaml -o out/judged.json
```

The second command judges recorded answers without running the agent again.

## Rubric

`configs/judges/grounded-answer.yaml` scores five criteria from 1 to 5:
relevance, instruction adherence, completeness, grounding and usefulness. An
answer passes with a mean of at least 4 and no criterion below 3. The judge
returns scores and TraceEval calculates the verdict.

The configuration has a hash, so every judgement can be traced to its prompt,
rubric, model and parameters. Each record also stores the explanation, tokens and
latency.

## Safeguards

- **Strict output.** The reply must match a schema: every criterion, whole numbers from 1 to 5, nothing extra. Anything else is an error, and an error is never a pass.
- **Untrusted answers.** The answer sits between tags with a random name, and the instructions say its content is data.
- **A different model family.** The agent is Qwen and the judge is Phi, which reduces self-preference.
- **No hidden reasoning.** The judge is asked for a short explanation based on evidence, not for its private reasoning.

`scripts/judge_robustness.py` tests wrong answers with and without manipulation
text. Results for the included judge are in the
[research report](RESEARCH_REPORT.md).

## Known weaknesses

LLM judges can prefer longer answers, prefer their own style, follow
instructions hidden in an answer, give different scores to the same input and
miss subtle factual errors. Small local models show these problems more often.
Do not use a judge in a required gate before you have measured its agreement with people.
