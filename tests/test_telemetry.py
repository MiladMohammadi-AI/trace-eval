"""Instrumentation, redaction, OTLP decoding, validation and storage."""

from __future__ import annotations

import asyncio
import json
import time
from itertools import pairwise

import pytest
from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
from opentelemetry.proto.trace.v1.trace_pb2 import ResourceSpans, ScopeSpans, Span
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

import traceeval
from traceeval import semconv as sc
from traceeval.agents import Agent
from traceeval.privacy import REDACTED, PrivacyPolicy
from traceeval.spans import PayloadError, SpanRecord, decode_otlp, validate_trace
from traceeval.storage import Store


def make(span_id: str = "a" * 16, parent: str | None = None, trace: str = "1" * 32, **extra) -> SpanRecord:
    base = {"name": "work", "start_ns": 1_000_000, "end_ns": 3_000_000}
    return SpanRecord(trace_id=trace, span_id=span_id, parent_span_id=parent, **{**base, **extra})


def test_agent_spans_form_one_tree(spans, config, dataset):
    agent = Agent(config("automation-baseline"))
    agent.run("Order 25 units of SKU-201, then notify the warehouse team.")
    root = next(s for s in spans if s.parent_span_id is None)
    assert root.name == "invoke_agent automation-agent"
    assert {s.trace_id for s in spans} == {root.trace_id}
    assert all(s.parent_span_id == root.span_id for s in spans if s is not root)
    tools = [s for s in spans if s.category == "tool"]
    assert [t.status for t in tools] == ["error", "unset", "unset"]
    assert tools[0].attributes[sc.ERROR_TYPE] == "TransientToolError"
    assert [t.attributes[sc.TOOL_ATTEMPT] for t in tools] == [1, 2, 1]
    assert all(root.start_ns <= s.start_ns <= s.end_ns <= root.end_ns for s in spans)
    assert validate_trace(spans) == []


def test_retrieval_and_model_spans(spans, config, dataset):
    Agent(config("knowledge-baseline"), documents=dataset.documents).run("Which day is the shared office day?")
    model = next(s for s in spans if s.category == "model")
    assert model.name == "chat fixture-extractive-1"
    assert model.attributes[sc.FIXTURE] is True
    assert model.attributes[sc.PROMPT_VERSION] == "1"
    assert sc.INPUT_TOKENS not in model.attributes  # A fixture has no tokens, so none are claimed.
    retrieval = next(s for s in spans if s.category == "retrieval")
    assert "remote-work" in retrieval.attributes[sc.DOCUMENT_IDS]


def test_short_spans_have_duration_and_order(spans):
    for i in range(50):
        with traceeval.span(f"step {i}"):
            pass
    assert all(s.duration_ms > 0 for s in spans)
    assert all(a.end_ns <= b.start_ns for a, b in pairwise(spans))
    assert abs(spans[0].start_ns - time.time_ns()) < 5e9


def test_muted_blocks_record_nothing(spans):
    with traceeval.instrumentation.muted(), traceeval.agent_span("warm-up"):
        pass
    assert spans == []


def test_context_crosses_a_process_boundary(spans):
    with traceeval.agent_span("caller"):
        headers = traceeval.inject_context({})
    assert headers["traceparent"].startswith("00-")
    with traceeval.span("remote work", context=traceeval.extract_context(headers)):
        pass
    remote, caller = (next(s for s in spans if n in s.name) for n in ("remote", "caller"))
    assert remote.trace_id == caller.trace_id
    assert remote.parent_span_id == caller.span_id


def test_tool_decorator_sync_async_and_errors(spans):
    @traceeval.tool("add")
    def add(a: int, b: int) -> int:
        return a + b

    @traceeval.tool()
    async def fetch(key: str) -> str:
        return key.upper()

    @traceeval.tool()
    def broken() -> None:
        raise ValueError("password=hunter2222")

    assert add(1, b=2) == 3
    assert asyncio.run(fetch("x")) == "X"
    with pytest.raises(ValueError):
        broken()
    assert [s.name for s in spans] == ["execute_tool add", "execute_tool fetch", "execute_tool broken"]
    assert spans[2].status == "error"
    assert "hunter2222" not in spans[2].model_dump_json()


def test_content_is_not_captured_by_default(spans, config):
    Agent(config("support-baseline")).run("Reset the login password of lee@example.com.")
    text = json.dumps([s.model_dump() for s in spans])
    assert "lee@example.com" not in text
    assert not any(k in sc.CONTENT_ATTRIBUTES for s in spans for k in s.attributes)


def test_content_capture_is_redacted():
    collected: list[SpanRecord] = []
    from traceeval.spans import CallbackExporter

    traceeval.init(
        "t", exporter=CallbackExporter(collected.extend), batch=False, policy=PrivacyPolicy(capture_content=True)
    )
    with traceeval.tool_span("send", arguments={"api_key": "short", "note": "to lee@example.com", "thinking": "x"}):
        pass
    traceeval.shutdown()
    arguments = json.loads(collected[0].attributes[sc.TOOL_ARGUMENTS])
    assert arguments == {"api_key": REDACTED, "note": "to [EMAIL]"}


@pytest.mark.parametrize(
    "secret",
    [
        "sk-" + "a1B2" * 8,
        "ghp_" + "a" * 36,
        "AKIA" + "ABCDEFGH12345678",
        "xoxb-" + "1234567890-abc",
        "eyJhbGciOiJI.eyJzdWIiOiIx.c2lnbmF0dXJl",
        "Bearer abcdef0123456789",
        "postgres://user:pa55word@db/x",
        "password: correct-horse",
        '"client_secret": "zzzzzzzz"',
        "-----BEGIN RSA PRIVATE KEY-----\nMIIabc\n-----END RSA PRIVATE KEY-----",
    ],
)
def test_secret_patterns(secret):
    cleaned = PrivacyPolicy().text(f"before {secret} after")
    assert REDACTED in cleaned
    assert cleaned.startswith("before") and cleaned.endswith("after")
    for part in (
        "a1B2a1B2",
        "aaaaaaaa",
        "ABCDEFGH1234",
        "7890-abc",
        "c2lnbmF0dXJl",
        "pa55word",
        "horse",
        "zzzz",
        "MIIabc",
    ):
        assert part not in cleaned


def test_redaction_leaves_normal_text_and_usage_alone():
    policy = PrivacyPolicy()
    text = "The password policy needs 14 characters. Tokens: 120. Task-based work."
    assert policy.text(text) == text
    kept = policy.attributes(
        {sc.INPUT_TOKENS: 12, "http.request.header.authorization": "abc", "my.reasoning_content": "x"}
    )
    assert kept == {sc.INPUT_TOKENS: 12, "http.request.header.authorization": REDACTED}


def test_custom_sensitive_fields_and_truncation():
    policy = PrivacyPolicy(sensitive_fields=frozenset({"patient_id"}), max_value_length=10)
    assert policy.attributes({"patient_id": "P1", "note": "x" * 50}) == {
        "patient_id": REDACTED,
        "note": "x" * 10 + "…[truncated]",
    }


def _otlp(*spans: Span) -> bytes:
    return ExportTraceServiceRequest(
        resource_spans=[ResourceSpans(scope_spans=[ScopeSpans(spans=spans)])]
    ).SerializeToString()


def _span(**extra) -> Span:
    base = {
        "trace_id": b"\x01" * 16,
        "span_id": b"\x02" * 8,
        "name": "ok",
        "start_time_unix_nano": 10,
        "end_time_unix_nano": 20,
    }
    return Span(**{**base, **extra})


def test_malformed_spans_are_rejected_individually():
    body = _otlp(
        _span(),
        _span(span_id=b""),
        _span(trace_id=b"\x00" * 16),
        _span(end_time_unix_nano=5),
        _span(name=""),
        _span(parent_span_id=b"\x02" * 8),
        _span(start_time_unix_nano=0),
    )
    records, errors = decode_otlp(body, "application/x-protobuf")
    assert len(records) == 1 and len(errors) == 6
    assert records[0].service == "unknown_service"


@pytest.mark.parametrize("kind", ["application/json", "application/x-protobuf"])
def test_unreadable_payloads(kind):
    with pytest.raises(PayloadError):
        decode_otlp(b"\xff\xfenot a payload", kind)


def test_otlp_json_and_protobuf_agree():
    exporter = InMemorySpanExporter()
    traceeval.init("svc", exporter=exporter, batch=False)
    with traceeval.span("work", attributes={"n": 1, "names": ["a", "b"]}):
        pass
    request = encode_spans(exporter.get_finished_spans())
    traceeval.shutdown()
    binary, _ = decode_otlp(request.SerializeToString(), "application/x-protobuf")
    span = binary[0]
    payload = {
        "resourceSpans": [
            {
                "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "svc"}}]},
                "scopeSpans": [
                    {
                        "spans": [
                            {
                                "traceId": span.trace_id,
                                "spanId": span.span_id,
                                "name": "work",
                                "kind": 1,
                                "startTimeUnixNano": str(span.start_ns),
                                "endTimeUnixNano": str(span.end_ns),
                                "attributes": [
                                    {"key": "n", "value": {"intValue": "1"}},
                                    {
                                        "key": "names",
                                        "value": {
                                            "arrayValue": {"values": [{"stringValue": "a"}, {"stringValue": "b"}]}
                                        },
                                    },
                                ],
                            }
                        ]
                    }
                ],
            }
        ]
    }
    text, errors = decode_otlp(json.dumps(payload).encode(), "application/json")
    assert errors == [] and text == binary


def test_trace_validation_reports_problems():
    issues = " ".join(
        validate_trace(
            [
                make("a" * 16, "b" * 16),
                make("b" * 16, "a" * 16),
                make("c" * 16, "d" * 16),
                make("e" * 16, attributes={sc.KIND: "model"}),
                make("f" * 16, attributes={sc.OPERATION: "execute_tool"}),
            ]
        )
    )
    for expected in ("parent cycle", "missing parent", sc.REQUEST_MODEL, sc.TOOL_NAME, "2 root spans"):
        assert expected in issues


def test_store_deduplicates_and_handles_late_spans(tmp_path):
    store = Store(tmp_path / "t.db")
    child = make("b" * 16, "a" * 16, status="error", attributes={sc.KIND: "tool", sc.TOOL_NAME: "x"})
    store.add_spans([child])
    assert store.get_trace("1" * 32)["status"] == "error"
    root = make(attributes={sc.AGENT_NAME: "bot"}, end_ns=9_000_000)
    assert store.add_spans([root, child]) == {"accepted": 1, "duplicates": 1, "rejected": 0}
    trace = store.get_trace("1" * 32)
    # The root span recovered, so the trace is OK while the error is still counted.
    assert (trace["status"], trace["error_count"], trace["span_count"], trace["agent"]) == ("ok", 1, 2, "bot")
    assert trace["duration_ms"] == 8.0
    store.close()


def test_store_redacts_untrusted_senders():
    store = Store(":memory:")
    store.add_spans([make(attributes={sc.INPUT_MESSAGES: "secret text", "note": "token sk-" + "a" * 20})])
    attributes = store.get_spans("1" * 32)[0]["attributes"]
    assert attributes == {"note": f"token {REDACTED}"}


def test_store_filters_and_paginates():
    store = Store(":memory:")
    for i in range(5):
        store.add_spans([make(trace=f"{i + 1:032x}", name=f"job_{i}", start_ns=1000 + i, end_ns=2_000_000 * (i + 1))])
    page = store.list_traces(limit=2, offset=2)
    assert page["total"] == 5 and len(page["items"]) == 2
    assert store.list_traces(search="job_3")["total"] == 1
    assert store.list_traces(search="%")["total"] == 0  # Wildcards are escaped.
    assert store.list_traces(min_duration_ms=7)["total"] == 2
    assert store.list_traces(status="error")["total"] == 0


def test_retention_deletes_old_traces():
    store = Store(":memory:")
    now = time.time_ns()
    store.add_spans([make(trace="1" * 32), make(trace="2" * 32, start_ns=now, end_ns=now + 5)])
    assert store.purge(1) == 1
    assert store.get_trace("1" * 32) is None and store.get_spans("1" * 32) == []
    assert store.get_trace("2" * 32) is not None


def test_token_totals_use_model_spans_only():
    store = Store(":memory:")
    usage = {sc.INPUT_TOKENS: 10, sc.OUTPUT_TOKENS: 4}
    store.add_spans(
        [
            make(attributes={sc.KIND: "agent", **usage}),
            make("b" * 16, "a" * 16, attributes={sc.KIND: "model", sc.REQUEST_MODEL: "m", **usage}),
        ]
    )
    trace = store.get_trace("1" * 32)
    assert (trace["input_tokens"], trace["output_tokens"]) == (10, 4)
