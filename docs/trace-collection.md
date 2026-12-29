# Trace collection

```mermaid
flowchart LR
    A[Agent with SDK] -- redacted spans --> B[POST /v1/traces]
    C[OpenTelemetry Collector] --> B
    B --> D{Decode}
    D -- unreadable --> E[400]
    D --> F{Validate each span}
    F -- invalid --> G[Rejected and counted]
    F -- valid --> H[Redact again]
    H --> I[(SQLite)]
```

## What happens to a request

- Bodies over 8 MB, or 32 MB after decompression, are refused.
- A payload that cannot be decoded returns 400.
- Each span is checked on its own. Invalid spans are rejected and reported in the OTLP partial success field, and the valid ones are stored.
- A span is identified by its trace ID and span ID. Repeated spans are ignored and counted, so exporters can retry safely.
- Late spans are welcome. The trace summary is recalculated each time.

A span is invalid if an ID is missing or zero, the name is empty, a time is
missing, it ends before it starts, or it is its own parent.

Structural problems, such as a missing parent or a cycle, do not cause
rejection. The trace page lists them.

## Status

A trace takes the status of its root span. If a tool failed but the agent
recovered, the trace is OK and the error is still counted.

## Search and export

The Traces page filters by text, status and duration. Exported files contain the
stored, redacted data:

```bash
traceeval traces export traces.jsonl
traceeval traces export traces.jsonl --run-id run-20261229-141145-6706cc
```

## Deletion

Traces older than the retention period are deleted when the server starts. You
can also delete one trace in the dashboard, or run:

```bash
traceeval traces purge --older-than-days 7
```

SQLite's secure delete setting overwrites removed rows. Copies in backups, file
system snapshots or earlier exports are not affected.

## Indexes

Three indexes support the queries the dashboard makes: newest traces, traces by
status, and traces by run. Text search scans the summary table.
