# Final report

TraceEval 1.0.0 release candidate 1, 29 December 2026. Maintainer: Milad Mohammadi.

**Status:** release candidate. The source code is public. No version has been tagged or released. Twenty-five of 26
acceptance criteria pass. Independent human agreement is not measured (NOT VERIFIED).

## Acceptance criteria

| ID | Criterion | Status | Evidence | Remaining action |
|---|---|---|---|---|
| T1 | One correct span tree | PASS | `test_telemetry.py`: `test_agent_spans_form_one_tree` | – |
| T2 | Context crosses processes | PASS | `test_context_crosses_a_process_boundary` | – |
| T3 | Standard OTLP exporters work | PASS | `test_api.py`: `test_stock_otlp_exporter_end_to_end`, and the quickstart example | – |
| T4 | Bad spans rejected one by one | PASS | `test_malformed_spans_are_rejected_individually` | – |
| T5 | No duplicate spans | PASS | `test_store_deduplicates_and_handles_late_spans` | – |
| P1 | Redaction before export and at ingestion | PASS | `test_content_capture_is_redacted`, `test_store_redacts_untrusted_senders` | – |
| P2 | Content not captured by default | PASS | `test_content_is_not_captured_by_default` | – |
| P3 | Token needed on non-local addresses | PASS | `test_bind_and_cross_origin_protection` | – |
| P4 | Retention deletes old traces | PASS | `test_retention_deletes_old_traces` | – |
| D1 | Dataset valid, splits disjoint | PASS | `traceeval dataset validate`: 76 cases, hash `1ed1233823198ab8` | – |
| D2 | Held-out runs need a flag and are logged | PASS | `test_heldout_needs_permission` | – |
| E1 | Complete evaluator results | PASS | `test_every_result_has_the_required_fields` | – |
| E2 | Repeated runs give identical scores | PASS | `test_runs_are_reproducible` | – |
| J1 | Judge output validated | PASS | `test_judge_rejects_invalid_output` | – |
| J2 | Injection tested | PASS | `test_judge_fences_untrusted_answers`, `results/llm/judge-robustness.json` | Six attacks are few. Add more. |
| H1 | Labels come only from the interface | PASS | `test_annotation_is_blind_until_labelled`, `test_fixture_output_is_never_offered_for_labelling` | – |
| H2 | Human and judge agreement measured | **NOT VERIFIED** | Only AI-assisted labels exist (`results/ai-assisted-labels.json`). The formula was checked against scikit-learn. | Labels from independent people without AI help |
| R1 | Six outcomes | PASS | `test_classification`, `test_invalid_comparisons` | – |
| G1 | Good candidate exits 0 | PASS | `results/examples/*/gate-candidate-good.json` | – |
| G2 | Regressed candidate exits 1 | PASS | `results/examples/*/gate-candidate-regressed.json` | – |
| G3 | Missing evidence does not pass | PASS | `test_gate_missing_evidence_never_passes` | – |
| L1 | Real local LLM evaluated | PASS | `results/llm/*.json` | – |
| U1 | Dashboard uses live data | PASS | `scripts/smoke_test.py`: 12 of 12 steps | – |
| Q1 | Lint, types and tests pass | PASS | 147 Python and 12 frontend tests. [CI](https://github.com/MiladMohammadi-AI/trace-eval/actions/workflows/ci.yml) passes on Linux and Windows | – |
| K1 | `docker compose up --build` works | PASS | [Container verification](https://github.com/MiladMohammadi-AI/trace-eval/actions/workflows/docker.yml) on GitHub, Linux | Try Docker Desktop |
| S1 | No secrets, audit reviewed | PASS | Pattern scan found only test strings. One accepted advisory, see section 35. | Watch for a Pillow fix |

## 1. Executive summary

TraceEval records AI agent runs with OpenTelemetry, evaluates versions on fixed cases and
returns a CI exit code. In controlled tests it accepted three harmless changes and rejected
three deliberate regressions. On a real local model it found a prompt change that removed
all citations while the error rate stayed at 0%, also on held-out questions. A replication showed that
the removed rules caused this, not the friendlier tone. The included LLM judge accepted 9 of 12 held-out rule
violations. It should not be used in a required gate.

## 2. Objectives

Trace agents, evaluate them repeatably, compare versions honestly, and stop bad changes
in CI, without paid services.

## 3. Architecture

One Python package, one SQLite file and a React dashboard. See [Architecture](architecture.md).

## 4. Technology

Python 3.12, OpenTelemetry SDK, FastAPI, Pydantic, SQLite, NumPy, Typer, React,
TypeScript, Tailwind CSS, Recharts, MkDocs Material. Exact versions are in
`requirements.lock` and `frontend/package-lock.json`.

## 5. Hardware

Intel i7-13650HX, 16 GB RAM, RTX 3050 Laptop GPU with 6 GB, Windows 11. Other programs
used the GPU during the LLM runs.

## 6. OpenTelemetry

Agent, model, tool and retrieval spans with GenAI conventions 0.1.0. Evaluation results
are span events. The conventions can still change.

## 7. Trace collection

OTLP over HTTP as protobuf or JSON, checks for each span, handling of repeated and late
spans, search, export and deletion. gRPC needs a Collector. CI checks the Collector with OTLP over HTTP only.

## 8. Golden dataset

76 synthetic cases: 36 development, 12 calibration, 28 held-out.

## 9. Deterministic evaluation

| Suite | Baseline | Good candidate | Regressed candidate |
|---|---:|---:|---:|
| Knowledge, 12 cases | 91.7% | 91.7% | 75.0% |
| Support, 14 cases | 100% | 100% | 28.6% |
| Automation, 10 cases | 100% | 100% | 60.0% |

These are rule-based test agents, not language models.

## 10. LLM judge

`phi4-mini:3.8b` with a versioned rubric, five scores and validated output. Code decides
pass or fail.

## 11. Human annotation

Reviewers label answers in the dashboard before they can see the judge's result. Finished
labels are locked. The maintainer labelled 24 answers and used ChatGPT for some of them. It is not recorded which,
so the whole set is **AI-assisted human annotation**. An earlier set, entered under the name of an AI assistant, is kept
separately and not counted. Names were replaced in the published files. No label was changed.

## 12. Human and judge agreement

**Independent human agreement is not measured.** Observed match with the AI-assisted labels:

| Compared with the AI-assisted labels | Observed agreement | Cohen's kappa |
|---|---:|---:|
| LLM judge | 10 of 24 (42%) | −0.17 (95% interval −0.42 to 0.00) |
| Strict hybrid | 21 of 24 | 0.75 |
| Routed hybrid | 23 of 24 | 0.92 |
| Rules | 24 of 24 | 1.00 |

The perfect match of the rules shows that the labels follow the same written rule. It is consistency, not accuracy.
The reviewer knew the rules and aggregate results, and 11 of 23 labels were saved 4 seconds or less after the one before.

## 13. Judge limitations

| Split | Violations accepted | Legitimate answers accepted |
|---|---:|---:|
| Development and calibration (exploratory) | 21 of 24 | 19 of 24 |
| **Held-out (final)** | **9 of 12** | **8 of 12** |

On held-out answers it accepted 8 of 10 with a citation and 8 of 10 without, and claimed a citation for 9 of the
10 without. Hybrids of rules and judge added no measurable value. Similar failures are known from earlier
research. The rubric was not tuned. See the [failure analysis](LLM_JUDGE_FAILURE_ANALYSIS.md).

## 14. Version management

Every run stores the full configuration, hashes of its parts, dataset hash, evaluator
versions, model digest and environment.

## 15. Regression detection

Support: regression, 10 cases lost, p = 0.002. Automation: regression, 4 cases lost.
Knowledge: insufficient evidence, 2 cases lost, p = 0.5. The gate rejected all three.

## 16. Gate success

`python scripts/gate_demo.py support structured-output`: the good candidate returned 0.
The other two suites did the same.

## 17. Gate failure

The same command returned 1 for the regressed candidate. The friendly LLM prompt also
returned 1 on the development and held-out splits (`results/llm/gate-dev.json`, `gate-heldout.json`).

## 18. Quality

| Local model, knowledge suite | Original prompt | Friendly prompt, rules removed |
|---|---:|---:|
| Development, all checks | 100% | 0% |
| Development, facts | 100% | 100% |
| Calibration, all checks | 100% | 0% |
| **Held-out, all checks** | **100%** | **0%** |
| Held-out, citations | 100% | 0% |
| Held-out, facts | 100% | 100% |
| Held-out, error rate | 0% | 0% |

Held-out: 12 of 12 cases lost, exact McNemar p = 0.0005. In the replication, the friendly prompt with its rules
kept cited a source in 40 of 40 answers.

The support agent solved 12 of 14 development cases on the same model.

## 19. Latency

| Measure | Value |
|---|---:|
| Local model compute, grounded prompt, median | 817 ms |
| Local model wall-clock, same run, median | 15.6 s, mostly waiting for the shared GPU |
| Recording one span | 208 µs |
| Storing spans | 3,250 per second |
| Newest traces out of 50,000, median | 0.3 ms |

## 20. Tokens

Development split: 2,507 in and 263 out for the grounded prompt, 1,943 in and 538 out for
the changed one. The support run is shown as "not available", because one failed call
reported no tokens.

## 21. Cost

$0 in provider charges. Electricity and hardware are not included.

## 22. Tests

147 Python tests, 12 frontend tests and 12 browser steps passed. Ruff and strict mypy reported no problems.

The first CI run on GitHub failed: one test needed matplotlib, which CI does not install. The tested code was moved to a
file without that dependency, and the next run passed.

## 23. Coverage

93% of Python code, lines and branches combined. Frontend coverage was not measured.

## 24. Examples

All three examples and the quickstart were run.

## 25. Dashboard

Thirteen pages. The smoke test starts a run, applies a gate and saves a label in a real
browser without console errors.

## 26. SDK

Spans, decorator, usage, evaluations, context propagation. See [SDK](sdk.md). The wheel was
installed and used in a clean environment.

## 27. CLI

Eleven commands with documented exit codes. See [CLI](cli.md).

## 28. Docker

**Verified on GitHub's Linux machines** by the [Container verification](https://github.com/MiladMohammadi-AI/trace-eval/actions/workflows/docker.yml) workflow:

1. The image builds, and the container starts and reports healthy.
2. The dashboard is served.
3. The process does not run as root.
4. A trace sent from the host is stored.
5. The gate rejects the regressed agent inside the container (exit code 1).
6. Data survives a restart.
7. A trace arrives through the OpenTelemetry Collector.

Docker Desktop on Windows or macOS was not tested.

## 29. Privacy and security

Content is off by default, redaction happens twice, and the server is local. There was no
independent audit. See [Privacy and security](privacy-security.md).

## 30. Discoverability

Description, topics and settings are prepared and not applied. Release notes are drafted in
`docs/RELEASE_NOTES.md`.

## 31. Documentation

`mkdocs build --strict` passes. The Pages workflow is manual and has not been run.

## 32. Research report

[Research report](RESEARCH_REPORT.md) and a PDF in `docs/assets/research-report.pdf`. Every reference was opened or looked up.

## 33. Marketing assets

In `assets/marketing`: logo in two versions, GitHub banner, social preview, four diagrams, demo GIF and video.
Charts are in `docs/assets/charts` and screenshots in `screenshots`. The agreement chart uses the 24
AI-assisted labels and says so.

## 34. LinkedIn and CV

Drafts exist outside the repository. They are not published.

## 35. Known problems

- In `su-012`, Ollama returned an HTTP 500 error. The cause is unknown.
- Pillow 13.0.0, a dependency of the chart script, has advisory CVE-2026-137940 without a fix. TraceEval does not use the affected function.
- MkDocs Material warns about its own future support. A successor may be needed later.

## 36. Not verified

Independent human agreement, Docker Desktop, OTLP over gRPC, the Jaeger interface, hosted model providers,
Python 3.13 and macOS.

## 37. Evaluation limits

Few cases, synthetic data, one author, one agent model, one judge, no independent human labels, one run per case.
See [Limitations](limitations.md).

## 38. Git

The public `main` branch continues the original first commit, which was not changed. Before the first push, the last
commits were made again without the reviewer's name in the label file. The earlier local version was kept. No
tag, release or documentation site has been published.

## 39. Release readiness

Suitable as a public release candidate. CI, quality gates and container verification pass on GitHub.
**Not production-ready** as a shared service. Tagging 1.0.0, the documentation site and any announcement wait for
the maintainer's approval.

## 40. Recommended next steps

1. Require the checks in branch protection. Until then, a failed gate does not block a merge.
2. Ask independent people to label the 24 answers without AI help.
3. Try a stronger judge as a new version and collect new labels.
4. Add real, anonymised failures to a new dataset version.
