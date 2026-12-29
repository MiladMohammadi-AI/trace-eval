"""SQLite storage for traces, runs, labels, comparisons and gate decisions."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from traceeval import semconv as sc
from traceeval.privacy import PrivacyPolicy
from traceeval.spans import SpanRecord

SCHEMA_VERSION = 1
_SCHEMA = """
CREATE TABLE IF NOT EXISTS spans (
  trace_id TEXT NOT NULL, span_id TEXT NOT NULL, parent_span_id TEXT, name TEXT NOT NULL,
  kind TEXT NOT NULL, category TEXT NOT NULL, service TEXT NOT NULL,
  start_ns INTEGER NOT NULL, end_ns INTEGER NOT NULL, status TEXT NOT NULL, status_message TEXT,
  attributes TEXT NOT NULL, events TEXT NOT NULL, received_at REAL NOT NULL,
  PRIMARY KEY (trace_id, span_id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS traces (
  trace_id TEXT PRIMARY KEY, root_name TEXT, service TEXT NOT NULL, agent TEXT, agent_version TEXT,
  model TEXT, run_id TEXT, case_id TEXT, correlation_id TEXT,
  start_ns INTEGER NOT NULL, end_ns INTEGER NOT NULL, duration_ms REAL NOT NULL, status TEXT NOT NULL,
  span_count INTEGER NOT NULL, error_count INTEGER NOT NULL, model_calls INTEGER NOT NULL,
  tool_calls INTEGER NOT NULL, input_tokens INTEGER, output_tokens INTEGER
);
CREATE INDEX IF NOT EXISTS idx_traces_start ON traces(start_ns DESC);
CREATE INDEX IF NOT EXISTS idx_traces_status ON traces(status, start_ns DESC);
CREATE INDEX IF NOT EXISTS idx_traces_run ON traces(run_id);
CREATE TABLE IF NOT EXISTS documents (
  kind TEXT NOT NULL, id TEXT NOT NULL, created_at REAL NOT NULL, status TEXT, body TEXT NOT NULL,
  PRIMARY KEY (kind, id)
);
CREATE INDEX IF NOT EXISTS idx_documents_created ON documents(kind, created_at DESC);
CREATE TABLE IF NOT EXISTS labels (
  item_id TEXT NOT NULL, reviewer TEXT NOT NULL, score INTEGER NOT NULL, passed INTEGER NOT NULL,
  justification TEXT NOT NULL, rubric_version TEXT NOT NULL, source TEXT NOT NULL,
  created_at REAL NOT NULL, updated_at REAL NOT NULL, content_correct INTEGER, follows_rules INTEGER,
  PRIMARY KEY (item_id, reviewer)
);
CREATE TABLE IF NOT EXISTS ingestion (
  id INTEGER PRIMARY KEY, at REAL NOT NULL, accepted INTEGER NOT NULL, duplicates INTEGER NOT NULL,
  rejected INTEGER NOT NULL
);
"""


class Store:
    """Thread-safe access to one SQLite file."""

    def __init__(self, path: str | Path = "data/traceeval.db", policy: PrivacyPolicy | None = None) -> None:
        self.path = str(path)
        # Content is dropped by the sending SDK. At ingestion it is kept only when allowed here too.
        self.policy = policy or PrivacyPolicy()
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(self.path, check_same_thread=False, timeout=15)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=NORMAL")
        self._db.execute("PRAGMA secure_delete=ON")
        found = self._db.execute("PRAGMA user_version").fetchone()[0]
        if found > SCHEMA_VERSION:
            raise RuntimeError(f"database schema {found} is newer than this version supports")
        self._db.executescript(_SCHEMA)
        columns = {row["name"] for row in self._db.execute("PRAGMA table_info(labels)")}
        for column in {"content_correct", "follows_rules"} - columns:
            self._db.execute(f"ALTER TABLE labels ADD COLUMN {column} INTEGER")
        self._db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")

    def close(self) -> None:
        with self._lock:
            self._db.close()

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock, self._db:
            yield self._db

    def _query(self, sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, params).fetchall()]

    # Traces -----------------------------------------------------------------
    def add_spans(self, spans: Sequence[SpanRecord], rejected: int = 0) -> dict[str, int]:
        """Store spans once each; a repeated (trace, span) pair counts as a duplicate."""
        accepted = 0
        now = time.time()
        with self._transaction() as db:
            for item in spans:
                cursor = db.execute(
                    "INSERT OR IGNORE INTO spans VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        item.trace_id,
                        item.span_id,
                        item.parent_span_id,
                        self.policy.text(item.name),
                        item.kind,
                        item.category,
                        self.policy.text(item.service),
                        item.start_ns,
                        item.end_ns,
                        item.status,
                        self.policy.text(item.status_message) if item.status_message else None,
                        json.dumps(self.policy.attributes(item.attributes), default=str),
                        json.dumps(
                            [{**e, "attributes": self.policy.attributes(e["attributes"])} for e in item.events],
                            default=str,
                        ),
                        now,
                    ),
                )
                accepted += cursor.rowcount
            for trace_id in {s.trace_id for s in spans}:
                self._summarise(db, trace_id)
            counts = {"accepted": accepted, "duplicates": len(spans) - accepted, "rejected": rejected}
            db.execute(
                "INSERT INTO ingestion(at, accepted, duplicates, rejected) VALUES (?,?,?,?)",
                (now, *counts.values()),
            )
        return counts

    def _summarise(self, db: sqlite3.Connection, trace_id: str) -> None:
        spans = [
            _span_row(r) for r in db.execute("SELECT * FROM spans WHERE trace_id=? ORDER BY start_ns", (trace_id,))
        ]
        root = next((s for s in spans if not s["parent_span_id"]), None)
        models = [s for s in spans if s["category"] == "model"]

        def first(key: str) -> Any:
            return next((s["attributes"][key] for s in spans if s["attributes"].get(key) is not None), None)

        def total(key: str) -> int | None:
            # Only model spans count: agent spans may repeat the same usage as a total.
            values = [s["attributes"][key] for s in models if s["attributes"].get(key) is not None]
            return int(sum(values)) if values else None

        start = min(s["start_ns"] for s in spans)
        end = max(s["end_ns"] for s in spans)
        # The root decides the outcome, so a recovered tool failure is not a failed trace.
        errors = sum(s["status"] == "error" for s in spans)
        status = ("error" if root["status"] == "error" else "ok") if root else ("error" if errors else "ok")
        db.execute(
            "INSERT OR REPLACE INTO traces VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                trace_id,
                root["name"] if root else None,
                (root or spans[0])["service"],
                first(sc.AGENT_NAME),
                first(sc.AGENT_VERSION),
                first(sc.REQUEST_MODEL),
                first(sc.RUN_ID),
                first(sc.CASE_ID),
                first(sc.CORRELATION_ID),
                start,
                end,
                (end - start) / 1e6,
                status,
                len(spans),
                errors,
                len(models),
                sum(s["category"] == "tool" for s in spans),
                total(sc.INPUT_TOKENS),
                total(sc.OUTPUT_TOKENS),
            ),
        )

    def list_traces(
        self,
        *,
        search: str | None = None,
        status: str | None = None,
        agent: str | None = None,
        service: str | None = None,
        run_id: str | None = None,
        min_duration_ms: float | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        where: list[str] = []
        params: list[Any] = []
        for column, value in (("status", status), ("agent", agent), ("service", service), ("run_id", run_id)):
            if value:
                where.append(f"{column} = ?")
                params.append(value)
        if min_duration_ms is not None:
            where.append("duration_ms >= ?")
            params.append(min_duration_ms)
        if search:
            escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            columns = ("trace_id", "root_name", "agent", "model", "case_id", "correlation_id")
            where.append("(" + " OR ".join(f"{c} LIKE ? ESCAPE '\\'" for c in columns) + ")")
            params.extend([f"%{escaped}%"] * len(columns))
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        # Only fixed column names are interpolated; every value is a bound parameter.
        total = self._query(f"SELECT COUNT(*) AS n FROM traces {clause}", params)[0]["n"]  # noqa: S608
        items = self._query(
            f"SELECT * FROM traces {clause} ORDER BY start_ns DESC LIMIT ? OFFSET ?",  # noqa: S608
            [*params, limit, offset],
        )
        return {"total": total, "limit": limit, "offset": offset, "items": items}

    def get_spans(self, trace_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM spans WHERE trace_id=? ORDER BY start_ns, end_ns DESC", (trace_id,)
            ).fetchall()
        return [_span_row(r) for r in rows]

    def get_trace(self, trace_id: str) -> dict[str, Any] | None:
        rows = self._query("SELECT * FROM traces WHERE trace_id=?", (trace_id,))
        return {**rows[0], "spans": self.get_spans(trace_id)} if rows else None

    def delete_trace(self, trace_id: str) -> bool:
        with self._transaction() as db:
            db.execute("DELETE FROM spans WHERE trace_id=?", (trace_id,))
            return db.execute("DELETE FROM traces WHERE trace_id=?", (trace_id,)).rowcount > 0

    def purge(self, older_than_days: float) -> int:
        """Delete traces that ended before the retention window."""
        cutoff = int((time.time() - older_than_days * 86400) * 1e9)
        with self._transaction() as db:
            db.execute(
                "DELETE FROM spans WHERE trace_id IN (SELECT trace_id FROM traces WHERE end_ns < ?)",
                (cutoff,),
            )
            removed = db.execute("DELETE FROM traces WHERE end_ns < ?", (cutoff,)).rowcount
        with self._lock:
            self._db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return removed

    def trace_stats(self) -> dict[str, Any]:
        row = self._query(
            "SELECT COUNT(*) AS traces, COALESCE(SUM(agent IS NOT NULL),0) AS agent_traces,"
            " COALESCE(SUM(status='error'),0) AS failed, SUM(input_tokens) AS input_tokens,"
            " SUM(output_tokens) AS output_tokens, COALESCE(SUM(model_calls),0) AS model_calls,"
            " COALESCE(SUM(tool_calls),0) AS tool_calls, COALESCE(SUM(span_count),0) AS spans FROM traces"
        )[0]
        row["durations_ms"] = [
            r["duration_ms"]
            for r in self._query("SELECT duration_ms FROM traces WHERE agent IS NOT NULL ORDER BY start_ns")
        ]
        return row

    def tool_stats(self) -> list[dict[str, Any]]:
        rows = self._query(
            "SELECT json_extract(attributes, '$.\"gen_ai.tool.name\"') AS tool,"
            " (end_ns-start_ns)/1e6 AS ms, status FROM spans WHERE category='tool'"
        )
        grouped: dict[str, dict[str, Any]] = {}
        for row in rows:
            entry = grouped.setdefault(row["tool"] or "unknown", {"durations": [], "errors": 0})
            entry["durations"].append(row["ms"])
            entry["errors"] += row["status"] == "error"
        return [{"tool": k, **v} for k, v in sorted(grouped.items())]

    def ingestion_stats(self) -> dict[str, Any]:
        return self._query(
            "SELECT COUNT(*) AS batches, COALESCE(SUM(accepted),0) AS accepted,"
            " COALESCE(SUM(duplicates),0) AS duplicates, COALESCE(SUM(rejected),0) AS rejected,"
            " MAX(at) AS last_at FROM ingestion"
        )[0]

    def record_rejected(self, count: int) -> None:
        with self._transaction() as db:
            db.execute(
                "INSERT INTO ingestion(at, accepted, duplicates, rejected) VALUES (?,0,0,?)",
                (time.time(), count),
            )

    # Runs, comparisons, gates and audit records --------------------------------
    def put(self, kind: str, id_: str, body: dict[str, Any], status: str | None = None) -> None:
        with self._transaction() as db:
            db.execute(
                "INSERT INTO documents VALUES (?,?,?,?,?) ON CONFLICT(kind,id) DO UPDATE SET"
                " status=excluded.status, body=excluded.body",
                (kind, id_, time.time(), status, json.dumps(body, default=str)),
            )

    def get(self, kind: str, id_: str) -> dict[str, Any] | None:
        rows = self._query("SELECT body FROM documents WHERE kind=? AND id=?", (kind, id_))
        return json.loads(rows[0]["body"]) if rows else None

    def documents(self, kind: str, limit: int = 200) -> list[dict[str, Any]]:
        rows = self._query(
            "SELECT body, created_at FROM documents WHERE kind=? ORDER BY created_at DESC LIMIT ?",
            (kind, limit),
        )
        return [{**json.loads(r["body"]), "stored_at": r["created_at"]} for r in rows]

    # Human labels ----------------------------------------------------------------
    def put_label(self, label: dict[str, Any]) -> None:
        now = time.time()
        with self._transaction() as db:
            db.execute(
                "INSERT INTO labels (item_id, reviewer, score, passed, justification, rubric_version, source,"
                " created_at, updated_at, content_correct, follows_rules) VALUES (?,?,?,?,?,?,?,?,?,?,?)"
                " ON CONFLICT(item_id, reviewer) DO UPDATE SET"
                " score=excluded.score, passed=excluded.passed, justification=excluded.justification,"
                " rubric_version=excluded.rubric_version, source=excluded.source, updated_at=excluded.updated_at,"
                " content_correct=excluded.content_correct, follows_rules=excluded.follows_rules",
                (
                    label["item_id"],
                    label["reviewer"],
                    label["score"],
                    int(label["passed"]),
                    label["justification"],
                    label["rubric_version"],
                    label["source"],
                    now,
                    now,
                    label["content_correct"],
                    label["follows_rules"],
                ),
            )

    def labels(self) -> list[dict[str, Any]]:
        flags = ("passed", "content_correct", "follows_rules")
        rows = self._query("SELECT * FROM labels ORDER BY created_at")
        return [{**r, **{k: None if r[k] is None else bool(r[k]) for k in flags}} for r in rows]


def _span_row(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["attributes"] = json.loads(data["attributes"])
    data["events"] = json.loads(data["events"])
    data["duration_ms"] = (data["end_ns"] - data["start_ns"]) / 1e6
    return data
