"""HTTP API, access control and the end-to-end OTLP path."""

from __future__ import annotations

import copy
import gzip
import json
import socket
import threading
import time

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

import traceeval
from tests.conftest import ROOT
from traceeval.api import Settings, create_app


@pytest.fixture
def app(tmp_path):
    return create_app(Settings(db=tmp_path / "t.db", root=ROOT, allowed_hosts=("testserver", "127.0.0.1")))


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


def wait(client, run_id):
    for _ in range(200):
        state = client.get(f"/api/runs/{run_id}/status").json()
        if state["status"] != "running":
            return state
        time.sleep(0.05)
    raise AssertionError("run did not finish")


def start(client, agent):
    response = client.post("/api/runs", json={"agent": agent})
    assert response.status_code == 202, response.text
    assert wait(client, response.json()["run_id"])["status"] == "completed"
    return response.json()["run_id"]


def test_evaluation_workflow(client):
    base, bad = start(client, "support-baseline"), start(client, "support-candidate-regressed")
    run = client.get(f"/api/runs/{base}").json()
    assert run["metrics"]["task_success_rate"]["value"] == 1 and all(c["success"] for c in run["cases"])
    comparison = client.post("/api/comparisons", json={"baseline": base, "candidate": bad}).json()
    assert comparison["overall"] == "regression"
    decision = client.post("/api/gates", json={"gate": "structured-output", "baseline": base, "candidate": bad}).json()
    assert decision["exit_code"] == 1 and decision["source"] == "dashboard"
    overview = client.get("/api/overview").json()
    assert overview["evaluations"]["runs"] == 2 and overview["alerts"][0]["outcome"] == "regression"
    assert overview["traces"]["input_tokens"] is None
    assert {t["tool"] for t in client.get("/api/resources").json()["tools"]} >= {"lookup_order"}
    traces = client.get("/api/traces", params={"run_id": base, "limit": 3}).json()
    assert traces["total"] == 14 and len(traces["items"]) == 3
    trace_id = traces["items"][0]["trace_id"]
    assert client.get(f"/api/traces/{trace_id}").json()["issues"] == []
    assert "attachment" in client.get(f"/api/traces/{trace_id}/export").headers["content-disposition"]
    assert client.delete(f"/api/traces/{trace_id}").status_code == 204
    assert client.get(f"/api/traces/{trace_id}").status_code == 404
    assert len(client.get("/api/gates").json()["decisions"]) == 1


def test_run_requests_are_validated(client, app):
    assert client.post("/api/runs", json={"agent": "nope"}).status_code == 404
    assert client.post("/api/runs", json={"agent": "../secret"}).status_code == 422
    assert client.post("/api/runs", json={"agent": "support-baseline", "split": "heldout"}).status_code == 422
    assert client.post("/api/runs", json={"agent": "support-baseline", "split": "calibration"}).status_code == 422
    with app.state.service.run_lock:
        assert client.post("/api/runs", json={"agent": "support-baseline"}).status_code == 409


def test_heldout_content_is_withheld(client):
    body = client.get("/api/datasets/1.0.0").json()
    held = [c for c in body["case_list"] if c["split"] == "heldout"]
    assert held and all(c["withheld"] and "input" not in c for c in held)
    assert "heldout" not in client.get("/api/datasets/1.0.0/export").text


def test_dataset_import(client):
    case = {"id": "one-1", "suite": "knowledge", "split": "dev", "input": "How many days?", "facts": ["25"]}
    payload = {"name": "mine", "version": "2.0.0", "cases": [case]}
    assert client.post("/api/datasets/validate", json={**payload, "version": "x"}).json()["valid"] is False
    assert client.post("/api/datasets/validate", json=payload).json()["valid"] is True
    assert client.post("/api/datasets/import", json=payload).status_code == 201
    assert client.post("/api/datasets/import", json=payload).status_code == 409
    assert client.get("/api/datasets/import-2.0.0").json()["cases"] == 1
    assert client.post("/api/datasets/import", content=b"[1]").status_code == 422


@pytest.fixture
def labelled(app, client, runs):
    """A calibration run built from fixture output, marked as LLM output only inside this test."""
    run = copy.deepcopy(runs["knowledge-baseline"]).model_dump(mode="json")
    run["dataset"]["split"], run["execution_kind"] = "calibration", "llm"
    for case in run["cases"]:
        case["judge"] = {
            "status": "ok", "judge": "j", "judge_version": "1", "judge_hash": "h", "rubric_version": "r", "model": "m",
            "scores": {"a": 5}, "mean_score": 5.0, "passed": True, "explanation": "fine",
        }  # fmt: skip
    app.state.service.store.put("run", run["run_id"], run)
    return client


def test_annotation_is_blind_until_the_review_is_finished(labelled):
    run_id = next(
        r["run_id"] for r in labelled.get("/api/runs").json()["items"] if r["dataset"]["split"] == "calibration"
    )
    before = labelled.get("/api/annotation/items", params={"reviewer": "MM"}).json()
    assert len(before["items"]) == 12 and all(i["judge"] is None for i in before["items"])
    item = before["items"][0]["item_id"]
    label = {"item_id": item, "reviewer": "MM", "score": 2, "passed": False, "justification": "Misses a part."}
    label |= {"content_correct": True, "follows_rules": False}
    assert labelled.post("/api/annotation/labels", json={**label, "score": 9}).status_code == 422
    assert labelled.post("/api/annotation/labels", json={**label, "item_id": "x"}).status_code == 404
    assert labelled.post("/api/annotation/labels", json=label).status_code == 201
    finish = {"reviewer": "MM"}
    assert labelled.post("/api/annotation/finish", json=finish).status_code == 409

    def visible() -> list[object]:
        """Everything the API shows about the judge while a review is open."""
        run = labelled.get(f"/api/runs/{run_id}").json()
        listed = next(r for r in labelled.get("/api/runs").json()["items"] if r["run_id"] == run_id)
        items = labelled.get("/api/annotation/items", params={"reviewer": "MM"}).json()["items"]
        found = [x["judge"] for x in (*items, *run["cases"]) if x["judge"]]
        return found + [k for k in (*run["metrics"], *listed["metrics"]) if k.startswith("judge")]

    assert visible() == []
    assert labelled.get("/api/calibration").json()["labelled_items"] == 0
    for other in before["items"][1:]:
        assert labelled.post("/api/annotation/labels", json={**label, "item_id": other["item_id"]}).status_code == 201
    assert visible() == []
    assert labelled.post("/api/annotation/finish", json=finish).status_code == 200
    assert len(visible()) >= 24
    assert labelled.post("/api/annotation/labels", json={**label, "score": 5}).status_code == 409
    other = labelled.get("/api/annotation/items", params={"reviewer": "Other"}).json()
    assert all(i["judge"] is None and i["label"] is None for i in other["items"])
    report = labelled.get("/api/calibration").json()
    assert report["labelled_items"] == 12 and len(report["disagreements"]) == 12
    exported = labelled.get("/api/annotation/export").json()["labels"][0]
    assert exported["source"] == "dashboard" and exported["reviewer"] == "MM"
    assert exported["content_correct"] is True and exported["follows_rules"] is False


def test_fixture_output_is_never_offered_for_labelling(client, app, runs):
    run = runs["knowledge-baseline"].model_dump(mode="json")
    run["dataset"]["split"] = "calibration"
    app.state.service.store.put("run", run["run_id"], run)
    assert client.get("/api/annotation/items").json()["items"] == []


def test_ingestion_errors(client):
    post = lambda body, **h: client.post("/v1/traces", content=body, headers=h).status_code  # noqa: E731
    protobuf = {"content-type": "application/x-protobuf"}
    assert post(b"x", **{"content-type": "text/plain"}) == 415
    assert post(b"\xff\xff", **protobuf) == 400
    assert post(b"junk", **protobuf, **{"content-encoding": "gzip"}) == 400
    assert post(b"", **protobuf, **{"content-encoding": "br"}) == 415
    assert post(b"0" * (9 * 1024 * 1024), **protobuf) == 413
    assert post(gzip.compress(b"0" * (33 * 1024 * 1024)), **protobuf, **{"content-encoding": "gzip"}) == 413
    bad = {"resourceSpans": [{"scopeSpans": [{"spans": [{"name": "x", "traceId": "zz"}]}]}]}
    reply = client.post("/v1/traces", json=bad)
    assert reply.status_code == 200 and reply.json()["partialSuccess"]["rejectedSpans"] == "1"
    assert client.get("/api/health").json()["ingestion"]["rejected"] == 2


def test_access_control(tmp_path):
    settings = Settings(db=tmp_path / "t.db", root=ROOT, token="s3cret", allowed_hosts=("testserver",))
    with TestClient(create_app(settings)) as client:
        assert client.get("/healthz").status_code == 200
        assert client.get("/api/overview").status_code == 401
        assert client.post("/v1/traces", content=b"").status_code == 401
        assert client.get("/api/overview", headers={"Authorization": "Bearer nope"}).status_code == 401
        assert client.get("/api/overview", headers={"Authorization": "Bearer s3cret"}).status_code == 200
        assert client.get("/healthz", headers={"Host": "evil.example"}).status_code == 400


def test_bind_and_cross_origin_protection(client):
    with pytest.raises(ValueError, match="refusing to bind"):
        Settings().check_bind("0.0.0.0")
    Settings().check_bind("127.0.0.1")
    Settings(token="x").check_bind("0.0.0.0")
    response = client.post("/api/runs", json={"agent": "support-baseline"}, headers={"Origin": "https://evil.example"})
    assert response.status_code == 403
    assert "frame-ancestors 'none'" in client.get("/healthz").headers["content-security-policy"]


def test_dashboard_files_do_not_escape(tmp_path):
    static = tmp_path / "dist"
    static.mkdir()
    (static / "index.html").write_text("dashboard")
    (tmp_path / "secret.txt").write_text("secret")
    settings = Settings(db=tmp_path / "t.db", root=ROOT, static=static, allowed_hosts=("testserver",))
    with TestClient(create_app(settings)) as client:
        assert client.get("/traces/abc").text == "dashboard"
        assert "secret" not in client.get("/%2e%2e/secret.txt").text
        assert client.get("/api/nothing").status_code == 404


def test_stock_otlp_exporter_end_to_end(app):
    """A real server receives traces from the unmodified OpenTelemetry exporter."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        traceeval.init("other-app", endpoint=f"http://127.0.0.1:{port}/v1/traces")
        with traceeval.agent_span("remote-agent", version="3.1.0") as span:
            trace_id = f"{span.get_span_context().trace_id:032x}"
            with traceeval.tool_span("search"):
                pass
        traceeval.shutdown()
        trace = httpx.get(f"http://127.0.0.1:{port}/api/traces/{trace_id}").json()
        assert (trace["service"], trace["agent"], trace["span_count"]) == ("other-app", "remote-agent", 2)
        assert trace["issues"] == [] and json.dumps(trace)
    finally:
        server.should_exit = True
        thread.join(5)
