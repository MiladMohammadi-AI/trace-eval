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
- Blind human annotation and judge agreement metrics.
- Paired regression detection with bootstrap intervals and six outcomes.
- Quality gates with documented exit codes, and GitHub Actions examples.
- Dashboard, CLI, HTTP API, Docker setup and documentation site.
