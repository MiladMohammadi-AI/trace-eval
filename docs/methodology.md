# Evaluation methodology

1. **Define expectations first.** Cases, evaluators and gate limits are fixed before a candidate is measured.
2. **Change one thing.** Each candidate differs from its baseline in one respect, so a result can be explained.
3. **Use the same conditions.** Both versions run the same cases with the same evaluators. TraceEval refuses other comparisons.
4. **Pair the results.** Differences are calculated per case, which removes variation between easy and hard cases.
5. **Show uncertainty.** Every difference has an interval, and small samples are labelled as weak evidence.
6. **Keep a clean test set.** Held-out cases are used once a configuration is final.
7. **Say what was measured.** Fixture runs and language model runs are labelled everywhere and cannot be compared with each other.
8. **Report gaps.** Missing values, failed evaluations and unlabelled data stay visible.

## Reproduce the results

Deterministic results are identical on every machine, apart from latency:

```bash
python examples/knowledge-assistant/run.py
python examples/customer-support/run.py
python examples/multi-tool-agent/run.py
```

Language model results need Ollama and can vary slightly:

```bash
traceeval run -a configs/agents/knowledge-llm-baseline.yaml -o out/base.json
traceeval run -a configs/agents/knowledge-llm-candidate.yaml -o out/cand.json
traceeval compare out/base.json out/cand.json
python scripts/judge_robustness.py
```

Charts and result tables are generated from the recorded files with
`python scripts/make_results.py`.

Every run file records the dataset version and hash, the complete agent
configuration, evaluator versions, judge configuration, processor, operating
system, Python version, sample counts, failures and missing metrics.
