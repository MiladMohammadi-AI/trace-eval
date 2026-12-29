# OpenTelemetry fundamentals

OpenTelemetry is a vendor-neutral standard for recording what software does.
TraceEval uses its traces.

A **trace** is the record of one request. A **span** is one timed step in it.
Spans have a parent, so together they form a tree:

```text
invoke_agent support-agent          82 ms
├── chat qwen3:4b-instruct          40 ms
├── execute_tool lookup_order        6 ms
└── chat qwen3:4b-instruct          35 ms
```

Every span carries a trace ID, its own span ID, its parent's ID, a start and end
time, a status and attributes such as the model name.

**OTLP** is the protocol that sends spans to a server. TraceEval accepts OTLP
over HTTP, so any OpenTelemetry SDK in any language can use it.

## How a trace crosses services

The caller adds a `traceparent` header with the trace ID and its span ID. The
receiver reads it and continues the same trace.

```mermaid
sequenceDiagram
    participant A as Agent service
    participant B as Tool service
    participant T as TraceEval
    A->>B: request with traceparent header
    B-->>A: response
    A->>T: spans for trace 4bf9…
    B->>T: spans for trace 4bf9…
    Note over T: One tree, whichever arrives first
```

## Conventions used here

TraceEval follows the
[OpenTelemetry GenAI semantic conventions](https://github.com/open-telemetry/semantic-conventions-genai)
version **0.1.0**. They have "Development" status and can change, so the names
are pinned in `src/traceeval/semconv.py`.

| Span | Name | Kind |
|---|---|---|
| Agent execution | `invoke_agent {agent}` | Internal |
| Model call | `chat {model}` | Client; internal for fixtures |
| Tool call | `execute_tool {tool}` | Internal |
| Retrieval | `retrieval` | Internal |

Evaluation results are `gen_ai.evaluation.result` events.

Two things differ from the conventions:

- Structured values are stored as JSON strings, because not every SDK can export nested attributes yet.
- Names that start with `traceeval.` belong to this project. They hold the agent version, configuration hash, run and case.
