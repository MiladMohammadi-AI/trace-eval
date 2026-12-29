# TraceEval 1.0.0 (draft)

Draft for the first release. Nothing has been tagged or published.

TraceEval traces AI agents with OpenTelemetry, tests every version against known cases, and
gives CI an exit code when quality drops. It runs locally and needs no paid API.

## Highlights

- OpenTelemetry tracing for agents, models, tools and retrieval, with redaction and no content capture by default
- 13 deterministic checks, an LLM judge, and a golden dataset with 76 synthetic cases
- Paired comparison with confidence intervals and an "insufficient evidence" result
- Quality gates for CI with documented exit codes
- Dashboard, CLI, Python SDK and HTTP API

## What the included experiment shows

- Changing a prompt's tone and removing its rules cut citations from 100% to 0% on 12 held-out questions. The error rate stayed at 0%.
- In a second test on development and calibration questions, the same tone with the rules kept did not reduce citations.
- The included LLM judge accepted 9 of 12 held-out answers that broke a rule. Combining it with the rules brought no measurable benefit for this requirement.

These results cover one 4B agent model and one 3.8B judge on synthetic data. They do not describe LLM judges in general.

## Known limits

- No independent human labels exist. The 24 published labels are AI-assisted.
- One shared token, no user roles, SQLite storage. Not meant as a shared production service.
- The GenAI semantic conventions can still change.

Full list: [limitations](limitations.md). All changes: [changelog](https://github.com/MiladMohammadi-AI/trace-eval/blob/main/CHANGELOG.md).
