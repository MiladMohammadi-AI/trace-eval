# Architecture

```mermaid
flowchart LR
    subgraph app [Your application]
        A[AI agent] --> S[Instrumentation]
    end
    S -- OTLP --> I[Trace ingestion]
    G[(Golden dataset)] --> R[Runner]
    V[Agent and prompt versions] --> R
    R --> A
    R --> D[Deterministic evaluators]
    R --> J[LLM judge]
    I --> M[(SQLite)]
    D --> M
    J --> M
    H[Human labels] --> M
    M --> C[Regression analysis]
    C --> Q[Quality gate]
    Q --> CI[CI exit code]
    M --> UI[Dashboard and API]
```

## Components

| Responsibility | Module |
|---|---|
| Instrumentation | `instrumentation.py`, `semconv.py` |
| Privacy | `privacy.py` |
| Ingestion and validation | `api.py`, `spans.py` |
| Storage | `storage.py` |
| Datasets | `datasets.py` |
| Reference agents | `agents/` |
| Deterministic evaluation | `evaluators/` |
| LLM evaluation | `judge.py` |
| Human labels and agreement | `api.py`, `calibration.py` |
| Versions | `versions.py` |
| Regression analysis | `regression.py`, `stats.py` |
| Quality gates | `gate.py` |
| Cost and budget | `costs.py` |
| CLI and dashboard | `cli.py`, `frontend/` |

## One evaluation

```mermaid
sequenceDiagram
    participant R as Runner
    participant A as Agent
    participant M as Model
    participant T as Tools
    participant E as Evaluators
    R->>R: Check budget, split and prompt leakage
    loop Every case
        R->>A: Input, in a fresh synthetic world
        A->>M: Messages
        M-->>A: Tool call
        A->>T: Validated arguments
        T-->>A: Result or error
        A->>M: Tool result
        M-->>A: Final answer
        A-->>R: Result and trace ID
        R->>E: Case and result
    end
    R->>M: Judge all answers, if configured
    R->>R: Calculate metrics, save the run
```

## Human calibration

```mermaid
flowchart LR
    A[LLM answers on<br>calibration split] --> J[Judge]
    A --> H[Reviewer, without<br>the judge's result]
    J --> K[Agreement metrics]
    H --> K
    K --> D{Good enough?}
    D -- yes --> U[Use the judge]
    D -- no --> N[New judge version] --> J
```

## Decisions

**One package instead of many top-level folders.** Evaluators, judges and gates
always change and ship together. One package under `src` avoids import problems
and keeps installation to one step.

**SQLite.** The target is one developer or one CI job. A single file needs no
service. The cost is one writer at a time and no shared access from several servers.

**Fixtures that behave.** The fixture model is a small rule-based program, not a
list of saved answers. It chooses tools by comparing text with tool descriptions
and answers from what retrieval returned. A worse configuration therefore causes a
real, repeatable failure that CI can test without a language model. It says
nothing about how a language model would react to the same change.

**Two layers of redaction.** The SDK redacts before data leaves the process. The
server redacts again because it cannot trust every sender.

**Fail when unsure.** Missing evidence, evaluator crashes, invalid judge output and
unclear drops all count against the candidate.

**The judge returns scores, code decides.** A model that returns its own verdict
can contradict its scores. TraceEval calculates pass or fail from the thresholds.
