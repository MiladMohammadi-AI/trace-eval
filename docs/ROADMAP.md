# Roadmap

Each phase follows: plan, implement, execute, test, review, fix, document, verify.
Status is tracked in [PROGRESS.md](PROGRESS.md); pass criteria are in
[ACCEPTANCE_CRITERIA.md](ACCEPTANCE_CRITERIA.md).

| Phase | Outcome | Exit measure |
|---|---|---|
| 0 Environment | Hardware and toolchain recorded | Environment table in PROGRESS.md |
| 1 Telemetry | SDK, redaction, OTLP decode, storage | Span tree survives SDK → OTLP → SQLite |
| 2 Dataset and agents | Versioned golden dataset, three agents | Dataset validates; every agent runs a case |
| 3 Evaluation | Deterministic evaluators, runner, versions | Same config gives the same scores twice |
| 4 Judge and humans | Versioned judge, blind labelling, agreement metrics | Judge output validated; injection fixtures tested |
| 5 Regression and gates | Paired comparison, gate exit codes | Good candidate exits 0, regressed candidate exits 1 |
| 6 API and dashboard | FastAPI and React, all pages on real data | Build, component tests and browser smoke test pass |
| 7 Delivery | Docker, CI, docs site, examples, report, visuals | Docs build strictly; secret scan is clean |

## After 1.0

- Collect human labels from two or more reviewers and publish agreement with intervals.
- PostgreSQL storage backend for multi-user deployments.
- OTLP/gRPC ingestion without a Collector in front.
- OTLP metrics and logs ingestion (only traces are stored today).
- Role-based access control in the dashboard.
