"""HTTP API: OTLP ingestion, evaluation control and dashboard data."""

from __future__ import annotations

import gzip
import hmac
import io
import ipaddress
import json
import os
import re
import secrets
import threading
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from google.protobuf import json_format
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from traceeval import __version__
from traceeval import instrumentation as otel
from traceeval.agents import AgentConfig, load_agent_config
from traceeval.agents.config import ConfigError
from traceeval.calibration import calibration_report
from traceeval.costs import Budget, BudgetError, load_prices
from traceeval.datasets import Dataset, DatasetError, build_dataset, load_dataset
from traceeval.evaluators import EVALUATORS
from traceeval.gate import evaluate_gate, load_gate_config
from traceeval.judge import JudgeConfig, load_judge_config
from traceeval.privacy import PrivacyPolicy
from traceeval.regression import compare_runs
from traceeval.runner import RunRecord, run_evaluation
from traceeval.spans import CallbackExporter, PayloadError, SpanRecord, decode_otlp, validate_trace
from traceeval.stats import quantile
from traceeval.storage import Store
from traceeval.versions import content_hash

MAX_BODY = 8 * 1024 * 1024
MAX_INFLATED = 32 * 1024 * 1024
_SLUG = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$"


@dataclass(frozen=True)
class Settings:
    db: Path = Path("data/traceeval.db")
    root: Path = Path(".")
    static: Path | None = None
    token: str | None = None
    capture_content: bool = False
    retention_days: float = 30.0
    allowed_hosts: tuple[str, ...] = ("127.0.0.1", "localhost", "[::1]")
    allow_unauthenticated_bind: bool = False

    @classmethod
    def from_environment(cls, db: Path | None = None) -> Settings:
        env = os.environ
        root = Path(env.get("TRACEEVAL_ROOT", "."))
        hosts = env.get("TRACEEVAL_ALLOWED_HOSTS")
        static = Path(env.get("TRACEEVAL_STATIC", root / "frontend" / "dist"))
        return cls(
            db=db or Path(env.get("TRACEEVAL_DB", "data/traceeval.db")),
            root=root,
            static=static if (static / "index.html").exists() else None,
            token=env.get("TRACEEVAL_API_TOKEN") or None,
            capture_content=env.get("TRACEEVAL_CAPTURE_CONTENT", "").lower() in {"1", "true"},
            retention_days=float(env.get("TRACEEVAL_RETENTION_DAYS", "30")),
            allowed_hosts=tuple(h.strip() for h in hosts.split(",")) if hosts else cls.allowed_hosts,
            allow_unauthenticated_bind=env.get("TRACEEVAL_CONTAINER_LOOPBACK", "") == "1",
        )

    def check_bind(self, host: str) -> None:
        """Refuse to expose an unauthenticated server beyond this machine."""
        try:
            loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            loopback = host == "localhost"
        if not loopback and not self.token and not self.allow_unauthenticated_bind:
            raise ValueError(f"refusing to bind {host} without TRACEEVAL_API_TOKEN")


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agent: str = Field(pattern=_SLUG)
    dataset: str = Field(default="1.0.0", pattern=_SLUG)
    split: Literal["dev", "calibration"] = "dev"
    evaluators: list[str] | None = None
    repeats: int = Field(default=1, ge=1, le=10)


class PairRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    baseline: str
    candidate: str


class GateRequest(PairRequest):
    gate: str = Field(pattern=_SLUG)


class LabelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item_id: str = Field(max_length=200)
    reviewer: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9 ._-]{1,39}$")
    score: int = Field(ge=1, le=5)
    content_correct: bool
    follows_rules: bool
    passed: bool
    justification: str = Field(min_length=5, max_length=1000)


class FinishRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reviewer: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9 ._-]{1,39}$")


class Service:
    """State shared by the routes."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.policy = PrivacyPolicy(capture_content=settings.capture_content)
        self.store = Store(settings.db, self.policy)
        self.started = time.time()
        self.run_lock = threading.Lock()
        for run in self.store.documents("run_status"):
            if run["status"] == "running":
                run.pop("stored_at")
                self.store.put("run_status", run["run_id"], {**run, "status": "interrupted"}, "interrupted")
        if settings.retention_days > 0:
            self.store.purge(settings.retention_days)

    def path(self, *parts: str) -> Path:
        return self.settings.root.joinpath(*parts)

    def agents(self) -> dict[str, AgentConfig]:
        return {p.stem: load_agent_config(p) for p in sorted(self.path("configs", "agents").glob("*.yaml"))}

    def dataset_versions(self) -> list[str]:
        shipped = [p.parent.name for p in self.path("datasets", "golden").glob("*/manifest.yaml")]
        imported = [f"import-{d['version']}" for d in self.store.documents("dataset")]
        return sorted(shipped) + sorted(imported)

    def dataset(self, version: str) -> Dataset:
        if version.startswith("import-"):
            body = self.store.get("dataset", version.removeprefix("import-"))
            if body is None:
                raise HTTPException(404, "dataset version not found")
            return build_dataset(body)
        if version not in self.dataset_versions():
            raise HTTPException(404, "dataset version not found")
        return load_dataset(self.path("datasets", "golden", version))

    def judge_config(self) -> JudgeConfig:
        return load_judge_config(self.path("configs", "judges", "grounded-answer.yaml"))

    def run(self, run_id: str) -> RunRecord:
        body = self.store.get("run", run_id)
        if body is None:
            raise HTTPException(404, "run not found")
        return RunRecord.model_validate(body)

    def runs(self) -> list[dict[str, Any]]:
        """Run summaries, newest first, without case details."""
        summaries = []
        for body in self.store.documents("run"):
            summary = {k: v for k, v in body.items() if k not in {"cases", "agent", "judge"}}
            summary["agent"] = {k: v for k, v in body["agent"].items() if k != "config"}
            summary["model"] = body["agent"]["config"]["model"]["id"]
            summary["has_judge"] = body.get("judge") is not None
            if self.judge_withheld(body):
                summary["metrics"] = {k: v for k, v in body["metrics"].items() if not k.startswith("judge_")}
            summaries.append(summary)
        return sorted(summaries, key=lambda r: r["created_at"], reverse=True)

    def finished_reviewers(self) -> set[str]:
        return {d["reviewer"] for d in self.store.documents("review_complete")}

    def judge_withheld(self, body: dict[str, Any]) -> bool:
        """Judge results on answers offered for labelling stay hidden until a reviewer has finished."""
        labelling = body["dataset"]["split"] == "calibration" and body["execution_kind"] == "llm"
        return labelling and not self.finished_reviewers()

    def calibration_items(self) -> list[dict[str, Any]]:
        """Real LLM answers from calibration runs. Fixture output is never offered for labelling."""
        data = {}
        items: list[dict[str, Any]] = []
        for body in self.store.documents("run"):
            if body["dataset"]["split"] != "calibration" or body["execution_kind"] != "llm":
                continue
            version = body["dataset"]["version"]
            if version not in data:
                data[version] = {c.id: c for c in self.dataset(version).cases}
            for case in body["cases"]:
                if case["repeat"] or case["result"]["error"]:
                    continue
                known = data[version].get(case["case_id"])
                items.append(
                    {
                        "item_id": f"{body['run_id']}:{case['case_id']}",
                        "case_id": case["case_id"],
                        "task": case["input"],
                        "answer": case["result"]["output"],
                        "sources": case["result"]["context"],
                        "reference": known.reference if known else None,
                        "judge": case.get("judge"),
                    }
                )
        # Order by a hash so reviewers cannot tell which agent version wrote an answer.
        return sorted(items, key=lambda i: content_hash(i["item_id"]))


async def read_body(request: Request, limit: int = MAX_BODY) -> bytes:
    """Read a request body with a hard size limit, including after decompression."""
    chunks = bytearray()
    async for chunk in request.stream():
        chunks += chunk
        if len(chunks) > limit:
            raise HTTPException(413, "request body is too large")
    encoding = request.headers.get("content-encoding", "identity").lower()
    if encoding == "identity":
        return bytes(chunks)
    if encoding != "gzip":
        raise HTTPException(415, "unsupported content encoding")
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(bytes(chunks))) as stream:
            data = stream.read(MAX_INFLATED + 1)
    except (OSError, EOFError) as error:
        raise HTTPException(400, "invalid gzip body") from error
    if len(data) > MAX_INFLATED:
        raise HTTPException(413, "decompressed body is too large")
    return data


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_environment()
    service = Service(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        service.store.close()

    app = FastAPI(
        title="TraceEval API",
        version=__version__,
        summary="Trace ingestion, evaluation runs, comparisons and quality gates.",
        lifespan=lifespan,
        openapi_url="/api/openapi.json",
        # The bundled documentation pages load scripts from a CDN, so they are turned off.
        docs_url=None,
        redoc_url=None,
    )
    app.state.service = service
    # Rejecting unknown Host headers blocks DNS rebinding against the local server.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(settings.allowed_hosts))

    @app.middleware("http")
    async def security_headers(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        # Browsers send Origin on cross-site writes; other sites must not drive this server.
        origin = request.headers.get("origin")
        if request.method not in {"GET", "HEAD", "OPTIONS"} and origin:
            host = request.headers.get("host", "")
            if origin.partition("://")[2] != host:
                return JSONResponse({"detail": "cross-origin request rejected"}, 403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:;"
            " frame-ancestors 'none'"
        )
        return response

    def authorize(request: Request) -> None:
        if settings.token is None:
            return
        scheme, _, given = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not hmac.compare_digest(given.encode(), settings.token.encode()):
            raise HTTPException(401, "missing or invalid token", {"WWW-Authenticate": "Bearer"})

    for kind in (ConfigError, DatasetError, BudgetError):

        @app.exception_handler(kind)
        async def invalid(_: Request, error: Exception) -> JSONResponse:
            return JSONResponse({"detail": str(error)}, 422)

    @app.get("/healthz", tags=["system"])
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(_ingest(service), dependencies=[Depends(authorize)])
    app.include_router(_routes(service), prefix="/api", dependencies=[Depends(authorize)])
    _mount_dashboard(app, settings.static)
    return app


def _ingest(service: Service) -> APIRouter:
    router = APIRouter(tags=["ingestion"])

    @router.post("/v1/traces", summary="OTLP/HTTP trace ingestion (protobuf or JSON)")
    async def ingest(request: Request) -> Response:
        content_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
        if content_type not in {"application/x-protobuf", "application/json"}:
            raise HTTPException(415, "use application/x-protobuf or application/json")
        body = await read_body(request)
        try:
            spans, errors = await run_in_threadpool(decode_otlp, body, content_type)
        except PayloadError as error:
            await run_in_threadpool(service.store.record_rejected, 1)
            raise HTTPException(400, str(error)) from error
        await run_in_threadpool(service.store.add_spans, spans, len(errors))
        reply = ExportTraceServiceResponse()
        if errors:
            reply.partial_success.rejected_spans = len(errors)
            reply.partial_success.error_message = "; ".join(errors[:5])
        if content_type == "application/json":
            return Response(json_format.MessageToJson(reply), media_type="application/json")
        return Response(reply.SerializeToString(), media_type="application/x-protobuf")

    return router


def _routes(service: Service) -> APIRouter:
    router = APIRouter()
    store = service.store
    router.include_router(_trace_routes(service), tags=["traces"])
    router.include_router(_run_routes(service), tags=["evaluation"])
    router.include_router(_human_routes(service), tags=["human evaluation"])
    router.include_router(_dataset_routes(service), tags=["datasets"])

    @router.get("/overview", tags=["system"])
    def overview() -> dict[str, Any]:
        stats = store.trace_stats()
        durations = stats.pop("durations_ms")
        runs = service.runs()
        checks = [e["passed"] for b in store.documents("run") for c in b["cases"] for e in c["evaluations"]]
        alerts = [
            {
                "comparison_id": c["comparison_id"],
                "agent": c["candidate"]["agent"],
                "baseline": c["baseline"]["version"],
                "candidate": c["candidate"]["version"],
                "outcome": c["overall"],
                "metrics": [m["metric"] for m in c["metrics"] if m["outcome"] == "regression"],
                "created_at": c["created_at"],
            }
            for c in store.documents("comparison")
            if c["overall"] in {"regression", "insufficient_evidence", "warning"}
        ]
        costs = [
            r["metrics"]["estimated_cost_usd"]["value"]
            for r in runs
            if r["metrics"].get("estimated_cost_usd", {}).get("value") is not None
        ]
        return {
            "traces": {
                **stats,
                "latency_p50_ms": quantile(durations, 0.5),
                "latency_p95_ms": quantile(durations, 0.95),
            },
            "evaluations": {"runs": len(runs), "passed": sum(checks), "failed": len(checks) - sum(checks)},
            "estimated_cost_usd": sum(costs) if costs else None,
            "alerts": alerts[:10],
            "runs": runs[:30],
        }

    @router.get("/resources", tags=["system"])
    def resources() -> dict[str, Any]:
        prices = load_prices(service.path("configs", "pricing", "prices.yaml"))
        tools = [
            {
                "tool": t["tool"],
                "calls": len(t["durations"]),
                "errors": t["errors"],
                "p50_ms": quantile(t["durations"], 0.5),
                "p95_ms": quantile(t["durations"], 0.95),
            }
            for t in store.tool_stats()
        ]
        return {"runs": service.runs(), "tools": tools, "prices": prices.model_dump()}

    @router.get("/health", tags=["system"])
    def health() -> dict[str, Any]:
        import httpx

        try:
            base = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
            reply = httpx.get(f"{base}/api/tags", timeout=1.5)
            models = sorted(m["name"] for m in reply.json()["models"])
            ollama: dict[str, Any] = {"available": True, "models": models}
        except (httpx.HTTPError, KeyError, ValueError):
            ollama = {"available": False, "models": []}
        size = Path(store.path).stat().st_size if Path(store.path).exists() else 0
        return {
            "version": __version__,
            "uptime_s": time.time() - service.started,
            "database": {"status": "ok", "size_bytes": size},
            "ingestion": store.ingestion_stats(),
            "evaluation": {"busy": service.run_lock.locked()},
            "ollama": ollama,
            "privacy": {
                "capture_content": service.settings.capture_content,
                "retention_days": service.settings.retention_days,
                "authentication": service.settings.token is not None,
            },
        }

    return router


def _trace_routes(service: Service) -> APIRouter:
    router = APIRouter(prefix="/traces")
    store = service.store

    @router.get("")
    def list_traces(
        search: Annotated[str | None, Query(max_length=200)] = None,
        status: Literal["ok", "error"] | None = None,
        agent: str | None = None,
        run_id: str | None = None,
        min_duration_ms: Annotated[float | None, Query(ge=0)] = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 25,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> dict[str, Any]:
        return store.list_traces(
            search=search,
            status=status,
            agent=agent,
            run_id=run_id,
            min_duration_ms=min_duration_ms,
            limit=limit,
            offset=offset,
        )

    @router.get("/{trace_id}")
    def get_trace(trace_id: str) -> dict[str, Any]:
        trace = store.get_trace(trace_id)
        if trace is None:
            raise HTTPException(404, "trace not found")
        spans = [SpanRecord.model_validate({k: v for k, v in s.items() if k != "category"}) for s in trace["spans"]]
        return {**trace, "issues": validate_trace(spans)}

    @router.get("/{trace_id}/export")
    def export_trace(trace_id: str) -> Response:
        trace = get_trace(trace_id)
        return Response(
            json.dumps(trace, indent=1, ensure_ascii=False),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="trace-{trace_id}.json"'},
        )

    @router.delete("/{trace_id}", status_code=204)
    def delete_trace(trace_id: str) -> None:
        if not store.delete_trace(trace_id):
            raise HTTPException(404, "trace not found")

    return router


def _run_routes(service: Service) -> APIRouter:
    router = APIRouter()
    store = service.store

    @router.get("/agents")
    def agents() -> list[dict[str, Any]]:
        return [
            {
                "id": key,
                "name": c.name,
                "version": c.version,
                "description": c.description,
                "suite": c.suite,
                "hash": c.hash,
                "components": c.component_hashes(),
                "execution_kind": c.execution_kind,
                "model": c.model.id,
            }
            for key, c in service.agents().items()
        ]

    @router.get("/evaluators")
    def evaluators() -> list[dict[str, str]]:
        return [{"id": e.id, "version": e.version} for e in EVALUATORS.values()]

    @router.get("/runs")
    def runs() -> dict[str, Any]:
        active = [r for r in store.documents("run_status", 20) if r["status"] != "completed"]
        return {"items": service.runs(), "active": active}

    @router.get("/runs/{run_id}")
    def run(run_id: str) -> dict[str, Any]:
        record = service.run(run_id)
        body = record.model_dump(mode="json")
        for item, case in zip(body["cases"], record.cases, strict=True):
            item["success"], item["score"] = case.success, case.score
        body["judge_withheld"] = any(c["judge"] for c in body["cases"]) and service.judge_withheld(body)
        if body["judge_withheld"]:
            body["metrics"] = {k: v for k, v in body["metrics"].items() if not k.startswith("judge_")}
            for item in body["cases"]:
                item["judge"] = None
        return body

    @router.post("/runs", status_code=202)
    def start_run(request: RunRequest) -> dict[str, str]:
        """Start one evaluation in the background. Held-out cases are only available from the CLI."""
        config = service.agents().get(request.agent)
        if config is None:
            raise HTTPException(404, "agent not found")
        dataset = service.dataset(request.dataset)
        if request.evaluators is not None and set(request.evaluators) - set(EVALUATORS):
            raise HTTPException(422, "unknown evaluator")
        if not dataset.select(config.suite, request.split):
            raise HTTPException(422, f"there are no {request.split} cases for {config.suite}")
        if not service.run_lock.acquire(blocking=False):
            raise HTTPException(409, "another evaluation is running")
        run_id = f"run-{datetime.now(UTC):%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
        state = {"run_id": run_id, "agent": request.agent, "status": "running", "done": 0, "total": 0}
        store.put("run_status", run_id, state, "running")

        def progress(done: int, total: int, _: str) -> None:
            state.update(done=done, total=total)
            store.put("run_status", run_id, state, "running")

        def work() -> None:
            try:
                # The server budget is always zero, so the dashboard cannot start paid models.
                budget = Budget(0.0, load_prices(service.path("configs", "pricing", "prices.yaml")))
                exporter = CallbackExporter(store.add_spans)
                otel.init("traceeval-runner", exporter=exporter, policy=service.policy)
                record = run_evaluation(
                    config,
                    dataset,
                    budget=budget,
                    split=request.split,
                    repeats=request.repeats,
                    evaluators=request.evaluators,
                    run_id=run_id,
                    progress=progress,
                )
                store.put("run", run_id, record.model_dump(mode="json"), record.status)
                state["status"] = "completed"
            except Exception as error:
                state.update(status="failed", error=service.policy.text(f"{type(error).__name__}: {error}"))
            finally:
                otel.shutdown()
                store.put("run_status", run_id, state, str(state["status"]))
                service.run_lock.release()

        threading.Thread(target=work, name=run_id, daemon=True).start()
        return {"run_id": run_id, "status": "running"}

    @router.get("/runs/{run_id}/status")
    def run_status(run_id: str) -> dict[str, Any]:
        state = store.get("run_status", run_id)
        if state is None:
            raise HTTPException(404, "run not found")
        return state

    @router.get("/comparisons")
    def comparisons() -> list[dict[str, Any]]:
        return store.documents("comparison")

    @router.post("/comparisons")
    def compare(request: PairRequest) -> dict[str, Any]:
        result = compare_runs(service.run(request.baseline), service.run(request.candidate))
        body = result.model_dump(mode="json")
        store.put("comparison", result.comparison_id, body, result.overall.value)
        return body

    @router.get("/gates")
    def gates() -> dict[str, Any]:
        configs = {
            p.stem: load_gate_config(p).model_dump(mode="json")
            for p in sorted(service.path("configs", "gates").glob("*.yaml"))
        }
        return {"configs": configs, "decisions": store.documents("gate")}

    @router.post("/gates")
    def run_gate(request: GateRequest) -> dict[str, Any]:
        path = service.path("configs", "gates", f"{request.gate}.yaml")
        if not path.is_file():
            raise HTTPException(404, "gate not found")
        decision = evaluate_gate(
            load_gate_config(path), service.run(request.candidate), service.run(request.baseline), source="dashboard"
        )
        body = decision.model_dump(mode="json")
        store.put("gate", decision.gate_id, body, "pass" if decision.passed else "fail")
        return body

    return router


def _human_routes(service: Service) -> APIRouter:
    router = APIRouter()
    store = service.store

    @router.get("/annotation/items")
    def items(reviewer: Annotated[str, Query(max_length=40)] = "") -> dict[str, Any]:
        """Items to label. The judge's results are sent only after the reviewer has finished every answer."""
        judge = service.judge_config()
        labels = store.labels()
        mine = {x["item_id"]: x for x in labels if reviewer and x["reviewer"] == reviewer}
        out = []
        finished = reviewer in service.finished_reviewers()
        for item in service.calibration_items():
            label = mine.get(item["item_id"])
            public = {k: v for k, v in item.items() if k not in {"judge", "item_id"}}
            verdict = item["judge"] if finished else None
            out.append({**public, "item_id": item["item_id"], "label": label, "judge": verdict})
        rubric = {
            "version": judge.rubric_version,
            "scale": judge.scale,
            "criteria": [c.model_dump() for c in judge.criteria],
        }
        labelled = sum(i["label"] is not None for i in out)
        return {"rubric": rubric, "items": out, "labelled": labelled, "finished": finished}

    @router.post("/annotation/labels", status_code=201)
    def label(request: LabelRequest) -> dict[str, str]:
        if request.item_id not in {i["item_id"] for i in service.calibration_items()}:
            raise HTTPException(404, "item not found")
        if request.reviewer in service.finished_reviewers():
            raise HTTPException(409, "this review is finished, so its labels can no longer change")
        version = service.judge_config().rubric_version
        store.put_label({**request.model_dump(), "rubric_version": version, "source": "dashboard"})
        return {"status": "saved"}

    @router.post("/annotation/finish")
    def finish(request: FinishRequest) -> dict[str, str]:
        """Lock a reviewer's labels, then allow the judge's results to be shown."""
        done = {x["item_id"] for x in store.labels() if x["reviewer"] == request.reviewer}
        missing = len({i["item_id"] for i in service.calibration_items()} - done)
        if missing or not done:
            raise HTTPException(409, f"{missing} answers are not labelled yet")
        finished_at = datetime.now(UTC).isoformat(timespec="seconds")
        store.put("review_complete", request.reviewer, {"reviewer": request.reviewer, "finished_at": finished_at})
        return {"status": "finished"}

    @router.get("/annotation/export")
    def export() -> dict[str, Any]:
        return {"exported_at": datetime.now(UTC).isoformat(timespec="seconds"), "labels": store.labels()}

    @router.get("/calibration")
    def calibration() -> dict[str, Any]:
        judge = service.judge_config()
        labels, finished = store.labels(), service.finished_reviewers()
        report = calibration_report(service.calibration_items(), [x for x in labels if x["reviewer"] in finished])
        waiting = {x["reviewer"] for x in labels} - finished
        if waiting:
            report["limitations"].append("A review is in progress. Its labels count once every answer is labelled.")
        config = {
            "name": judge.name,
            "version": judge.version,
            "hash": judge.hash,
            "model": judge.model.id,
            "pass_mean": judge.pass_mean,
            "pass_minimum": judge.pass_minimum,
        }
        return {**report, "judge": config}

    return router


def _dataset_routes(service: Service) -> APIRouter:
    router = APIRouter(prefix="/datasets")

    @router.get("")
    def datasets() -> list[dict[str, Any]]:
        return [{"id": v, **service.dataset(v).summary()} for v in service.dataset_versions()]

    @router.get("/{version}")
    def dataset(version: str) -> dict[str, Any]:
        """Cases for inspection. Held-out content is withheld to prevent tuning against it."""
        data = service.dataset(version)
        cases = []
        for case in data.cases:
            body = case.model_dump(mode="json", by_alias=True, exclude_defaults=True)
            if case.split == "heldout":
                body = {k: body[k] for k in ("id", "suite", "split", "tags") if k in body} | {"withheld": True}
            cases.append(body)
        return {**data.summary(), "case_list": cases, "schemas": data.schemas}

    @router.get("/{version}/export")
    def export(version: str) -> PlainTextResponse:
        data = service.dataset(version)
        visible = data.model_copy(update={"cases": [c for c in data.cases if c.split != "heldout"]})
        return PlainTextResponse(
            visible.to_jsonl(),
            media_type="application/x-ndjson",
            headers={"Content-Disposition": f'attachment; filename="golden-{data.version}.jsonl"'},
        )

    @router.post("/validate")
    async def validate(request: Request) -> dict[str, Any]:
        try:
            return {"valid": True, "summary": (await _uploaded(request)).summary()}
        except DatasetError as error:
            return {"valid": False, "problems": str(error).split("; ")}

    @router.post("/import", status_code=201)
    async def import_dataset(request: Request) -> dict[str, Any]:
        """Store a new version. Existing versions cannot be replaced."""
        data = await _uploaded(request)
        if service.store.get("dataset", data.version):
            raise HTTPException(409, f"version {data.version} was already imported")
        service.store.put("dataset", data.version, data.model_dump(mode="json", by_alias=True))
        return {"id": f"import-{data.version}", **data.summary()}

    return router


async def _uploaded(request: Request) -> Dataset:
    try:
        payload = json.loads(await read_body(request, 2 * 1024 * 1024))
    except (ValueError, RecursionError) as error:
        raise DatasetError("the file is not valid JSON") from error
    if not isinstance(payload, dict):
        raise DatasetError("the file must contain one JSON object with name, version and cases")
    return build_dataset(payload)


def _mount_dashboard(app: FastAPI, static: Path | None) -> None:
    if static is None:

        @app.get("/", include_in_schema=False)
        def missing() -> PlainTextResponse:
            return PlainTextResponse("The dashboard is not built. Run: cd frontend && npm ci && npm run build")

        return
    root = static.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def dashboard(path: str) -> FileResponse:
        if re.match(r"(api|v1)(/|$)", path):
            raise HTTPException(404, "not found")
        target = (root / path).resolve()
        if path and target.is_relative_to(root) and target.is_file():
            return FileResponse(target)
        return FileResponse(root / "index.html")
