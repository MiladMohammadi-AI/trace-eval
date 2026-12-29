# Changelog

This project follows [Semantic Versioning](https://semver.org) and
[Keep a Changelog](https://keepachangelog.com).

## [Unreleased]

### 1.0.0 release candidate 1 (not tagged or published)

#### Added

- OpenTelemetry SDK for agent, model, tool, retrieval and evaluation spans, using GenAI semantic conventions 0.1.0.
- OTLP/HTTP ingestion (protobuf and JSON) with per-span validation and duplicate handling.
- Redaction before export and at ingestion. Content capture is off by default.
- Golden dataset 1.0.0: 76 synthetic cases in development, calibration and held-out splits.
- Thirteen deterministic evaluators and a registry for custom ones.
- LLM judge with a versioned rubric, validated output and fenced candidate text.
- Blind human annotation: the judge stays hidden until a review is finished, and finished labels are locked.
- Judge agreement metrics, and a label export that records whether AI helped, replaces names and never overwrites labels.
- Analysis of why the LLM judge accepted rule violations, with a protocol and raw data.
- Container verification in GitHub Actions (not run yet).
- Paired regression detection with bootstrap intervals and six outcomes.
- Quality gates with documented exit codes, and GitHub Actions examples.
- Dashboard, CLI, HTTP API, Docker setup and documentation site.
- Three runnable examples, benchmarks, charts and recorded results for fixture agents and a local language model.

#### Fixed during development

- Spans could show 0.00 ms or the wrong order on Windows, because the system clock moves in coarse steps.
- Latency changes under 10 ms were reported as regressions.
- Warm-up requests were stored as traces.
- Latency was compared even when most of the time was spent waiting for a busy model server.
- Waterfall durations were cut off in windows about 1280 pixels wide.
- One GitHub issue template and the judge configuration contained invalid YAML.
