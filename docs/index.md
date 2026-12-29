# TraceEval

TraceEval records what an AI agent does, tests it against known cases, and tells
your CI pipeline whether a new version is worse than the old one.

- **Observe.** Send OpenTelemetry traces from any application and inspect every model and tool call.
- **Evaluate.** Check answers with deterministic rules first, and with an LLM judge where rules cannot decide.
- **Decide.** Compare two versions case by case and fail the build when quality drops.

It runs on one machine, needs no paid API and stores data in one SQLite file.

[Get started](getting-started.md){ .md-button .md-button--primary }
[Instrument your agent](instrumentation.md){ .md-button }

## Find an answer

| Question | Page |
|---|---|
| How do I trace an AI agent with OpenTelemetry? | [Instrumentation guide](instrumentation.md) |
| How do I evaluate an agent workflow automatically? | [Deterministic evaluators](evaluators.md) |
| How do I build a golden dataset? | [Golden datasets](golden-datasets.md) |
| How do I check an LLM judge against people? | [Judge calibration](judge-calibration.md) |
| How do I detect a prompt regression? | [Regression detection](regression-detection.md) |
| How do I block a pull request that makes an agent worse? | [CI quality gates](quality-gates.md) |
| How do I measure LLM latency and cost? | [Latency and cost](latency-and-cost.md) |
