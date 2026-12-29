"""Measure tracing overhead, ingestion throughput and query time.

Usage: python benchmarks/benchmark.py [OUTPUT_JSON]   (about 20 seconds)
"""

from __future__ import annotations

import json
import secrets
import statistics
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

import traceeval
from traceeval import instrumentation as otel
from traceeval.runner import environment
from traceeval.spans import decode_otlp
from traceeval.storage import Store

INDEXES = {
    "idx_traces_start": "traces(start_ns DESC)",
    "idx_traces_status": "traces(status, start_ns DESC)",
    "idx_traces_run": "traces(run_id)",
}


def timed_ms(action, repeats: int, after=lambda: None) -> dict[str, float]:
    samples = []
    for _ in range(repeats):
        start = time.perf_counter()
        action()
        samples.append((time.perf_counter() - start) * 1000)
        after()  # Not timed.
    return {"median_ms": statistics.median(samples), "p95_ms": statistics.quantiles(samples, n=20)[-1]}


def span_overhead() -> dict[str, float]:
    exporter = InMemorySpanExporter()
    traceeval.init("bench", exporter=exporter)

    def spans() -> None:
        for _ in range(1000):
            with traceeval.tool_span("work", arguments={"id": 1}):
                pass

    def muted() -> None:
        with otel.muted():
            spans()

    muted()
    recorded = timed_ms(spans, 20, after=traceeval.flush)["median_ms"]
    silent = timed_ms(muted, 20)["median_ms"]
    traceeval.shutdown()
    return {"microseconds_per_recorded_span": recorded, "microseconds_per_muted_span": silent}


def ingestion(path: Path, batches: int = 60, traces: int = 20) -> dict[str, float]:
    payloads = []
    for _ in range(batches):
        exporter = InMemorySpanExporter()
        traceeval.init("bench", exporter=exporter, batch=False)
        for _ in range(traces):
            with traceeval.agent_span("bench-agent"):
                for _ in range(5):
                    with traceeval.tool_span("work"):
                        pass
        payloads.append(encode_spans(exporter.get_finished_spans()).SerializeToString())
    traceeval.shutdown()
    store = Store(path)
    start = time.perf_counter()
    for body in payloads:
        store.add_spans(decode_otlp(body, "application/x-protobuf")[0])
    seconds = time.perf_counter() - start
    store.close()
    count = batches * traces * 6
    return {"spans": count, "spans_per_batch": traces * 6, "seconds": seconds, "spans_per_second": count / seconds}


def queries(path: Path, count: int = 50_000) -> dict[str, dict[str, dict[str, float]]]:
    store = Store(path)
    rows = [
        (
            *(secrets.token_hex(16), "root", "svc", "agent", "1", "m", f"run-{i % 500}", None, None, i, i + 5, 0.1),
            *("error" if i % 50 == 0 else "ok", 6, 0, 1, 4, None, None),
        )
        for i in range(count)
    ]
    db = store._db
    with db:
        db.executemany(f"INSERT INTO traces VALUES ({','.join('?' * 19)})", rows)
    cases = {
        "newest": lambda: store.list_traces(limit=25),
        "failed": lambda: store.list_traces(status="error", limit=25),
        "one run": lambda: store.list_traces(run_id="run-7", limit=25),
        "text search": lambda: store.list_traces(search="run", limit=25),
    }
    result = {name: {"with_indexes": timed_ms(action, 30)} for name, action in cases.items()}
    for index in INDEXES:
        db.execute(f"DROP INDEX {index}")
    for name, action in cases.items():
        result[name]["without_indexes"] = timed_ms(action, 30)
    store.close()
    return result


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        report = {
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "environment": environment(),
            "span_overhead": span_overhead(),
            "ingestion": ingestion(Path(folder) / "ingest.db"),
            "queries_50k_traces": queries(Path(folder) / "query.db"),
        }
    text = json.dumps(report, indent=1) + "\n"
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
