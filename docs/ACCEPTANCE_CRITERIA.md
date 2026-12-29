# Acceptance criteria

Defined before implementation. Final status and evidence are in `docs/FINAL_REPORT.md`.

| ID | Criterion | How it is verified |
|---|---|---|
| T1 | Agent, model, tool, retrieval and evaluation spans form one correct tree | Automated test |
| T2 | Trace context propagates across a process boundary | Automated test on W3C headers |
| T3 | Any OTLP/HTTP exporter can send traces to TraceEval | End-to-end test with the stock exporter |
| T4 | Malformed spans are rejected individually and reported | Automated test |
| T5 | Duplicate spans are not stored twice | Automated test |
| P1 | Secrets are redacted before export and again at ingestion | Automated test |
| P2 | Prompt and response content is not captured by default | Automated test |
| P3 | The server refuses a non-loopback bind without a token | Automated test |
| P4 | Retention deletes expired traces | Automated test |
| D1 | The golden dataset validates and has disjoint splits | `traceeval dataset validate` |
| D2 | Held-out runs need an explicit flag and are logged | Automated test |
| E1 | Every evaluator returns ID, score, evidence, explanation and duration | Automated test |
| E2 | A deterministic run repeated gives identical scores | Automated test |
| J1 | Judge output is schema-validated and invalid output is an error | Automated test |
| J2 | Candidate text is treated as data; injection fixtures are tested | Automated test and a recorded live run |
| H1 | Human labels come only from the annotation interface | Provenance fields and review |
| H2 | Human-versus-judge agreement is measured | Needs genuine labels from a reviewer |
| R1 | Six outcomes are distinguished, including invalid comparison | Automated test |
| G1 | A good candidate exits 0 | Recorded command |
| G2 | A regressed candidate exits 1 | Recorded command |
| G3 | Missing evidence exits non-zero | Automated test |
| L1 | A real local LLM is evaluated and labelled as such | Recorded run artifact |
| U1 | All dashboard pages use live API data | Browser smoke test |
| Q1 | Ruff, mypy strict, pytest and frontend tests pass | CI commands run locally |
| K1 | `docker compose up --build` works | Needs a machine with Docker |
| S1 | No secrets in the repository; dependency audit reviewed | Scan output |
