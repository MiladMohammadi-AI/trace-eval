"""Span records, OTLP decoding and trace validation."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Sequence
from typing import Any, Literal

from google.protobuf import json_format
from google.protobuf.message import DecodeError
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
from opentelemetry.proto.common.v1.common_pb2 import AnyValue, KeyValue
from opentelemetry.proto.trace.v1.trace_pb2 import Span as ProtoSpan
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult
from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

from traceeval import semconv as sc

SpanStatus = Literal["unset", "ok", "error"]
_STATUS: dict[int, SpanStatus] = {0: "unset", 1: "ok", 2: "error"}
_MAX_NS = 2**63 - 1


class SpanRecord(BaseModel):
    trace_id: str
    span_id: str
    parent_span_id: str | None = None
    name: str = Field(min_length=1, max_length=512)
    kind: str = "INTERNAL"
    start_ns: int = Field(gt=0, le=_MAX_NS)
    end_ns: int = Field(gt=0, le=_MAX_NS)
    status: SpanStatus = "unset"
    status_message: str | None = None
    service: str = "unknown_service"
    attributes: dict[str, Any] = Field(default_factory=dict)
    events: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("trace_id")
    @classmethod
    def _trace_id(cls, value: str) -> str:
        if not re.fullmatch(r"[0-9a-f]{32}", value) or set(value) == {"0"}:
            raise ValueError("trace_id must be 32 hex characters and not all zero")
        return value

    @field_validator("span_id")
    @classmethod
    def _span_id(cls, value: str) -> str:
        if not re.fullmatch(r"[0-9a-f]{16}", value) or set(value) == {"0"}:
            raise ValueError("span_id must be 16 hex characters and not all zero")
        return value

    @model_validator(mode="after")
    def _times(self) -> SpanRecord:
        if self.end_ns < self.start_ns:
            raise ValueError("span ends before it starts")
        if self.parent_span_id == self.span_id:
            raise ValueError("span is its own parent")
        return self

    @property
    def duration_ms(self) -> float:
        return (self.end_ns - self.start_ns) / 1e6

    @property
    def category(self) -> str:
        explicit = self.attributes.get(sc.KIND)
        if isinstance(explicit, str):
            return explicit
        operation = self.attributes.get(sc.OPERATION)
        return {
            "invoke_agent": "agent",
            "chat": "model",
            "generate_content": "model",
            "text_completion": "model",
            "execute_tool": "tool",
            "retrieval": "retrieval",
        }.get(str(operation), "other")


class PayloadError(ValueError):
    """The whole OTLP payload could not be decoded."""


def _any_value(value: AnyValue) -> Any:
    which = value.WhichOneof("value")
    if which is None:
        return None
    if which == "array_value":
        return [_any_value(v) for v in value.array_value.values]
    if which == "kvlist_value":
        return _attributes(value.kvlist_value.values)
    if which == "bytes_value":
        return f"[{len(value.bytes_value)} bytes]"
    return getattr(value, which)


def _attributes(pairs: Iterable[KeyValue]) -> dict[str, Any]:
    return {pair.key: _any_value(pair.value) for pair in pairs}


def _hex_ids_to_base64(payload: Any) -> Any:
    """OTLP/JSON encodes IDs as hex, while protobuf JSON expects base64."""
    import base64

    if isinstance(payload, dict):
        out = {}
        for key, value in payload.items():
            if key in {"traceId", "spanId", "parentSpanId"} and isinstance(value, str):
                try:
                    out[key] = base64.b64encode(bytes.fromhex(value)).decode()
                except ValueError:
                    out[key] = ""  # Reported later as an invalid span.
            else:
                out[key] = _hex_ids_to_base64(value)
        return out
    if isinstance(payload, list):
        return [_hex_ids_to_base64(v) for v in payload]
    return payload


def decode_otlp(body: bytes, content_type: str) -> tuple[list[SpanRecord], list[str]]:
    """Decode an OTLP trace request into valid spans and per-span errors."""
    try:
        if "json" in content_type:
            request = json_format.ParseDict(
                _hex_ids_to_base64(json.loads(body)), ExportTraceServiceRequest(), ignore_unknown_fields=True
            )
        else:
            request = ExportTraceServiceRequest.FromString(body)
    except (DecodeError, json_format.ParseError, ValueError, RecursionError) as error:
        raise PayloadError(f"payload is not a valid OTLP trace request: {type(error).__name__}") from error

    records: list[SpanRecord] = []
    errors: list[str] = []
    for resource_spans in request.resource_spans:
        service = str(_attributes(resource_spans.resource.attributes).get("service.name", "unknown_service"))
        for scope_spans in resource_spans.scope_spans:
            for item in scope_spans.spans:
                try:
                    records.append(_from_proto(item, service))
                except ValidationError as error:
                    reasons = "; ".join(e["msg"] for e in error.errors())
                    errors.append(f"span {item.span_id.hex() or '<missing id>'}: {reasons}")
    return records, errors


def _from_proto(item: ProtoSpan, service: str) -> SpanRecord:
    return SpanRecord(
        trace_id=item.trace_id.hex(),
        span_id=item.span_id.hex(),
        parent_span_id=item.parent_span_id.hex() or None,
        name=item.name,
        kind=ProtoSpan.SpanKind.Name(item.kind).removeprefix("SPAN_KIND_"),
        start_ns=item.start_time_unix_nano,
        end_ns=item.end_time_unix_nano,
        status=_STATUS.get(item.status.code, "unset"),
        status_message=item.status.message or None,
        service=service,
        attributes=_attributes(item.attributes),
        events=[
            {"name": e.name, "time_ns": e.time_unix_nano, "attributes": _attributes(e.attributes)} for e in item.events
        ],
    )


def from_readable(item: ReadableSpan) -> SpanRecord:
    context = item.get_span_context()
    if context is None:
        raise ValueError("span has no context")
    return SpanRecord(
        trace_id=f"{context.trace_id:032x}",
        span_id=f"{context.span_id:016x}",
        parent_span_id=f"{item.parent.span_id:016x}" if item.parent else None,
        name=item.name,
        kind=item.kind.name,
        start_ns=item.start_time or 0,
        end_ns=item.end_time or 0,
        status=_STATUS[item.status.status_code.value],
        status_message=item.status.description,
        service=str(item.resource.attributes.get("service.name", "unknown_service")),
        attributes={k: list(v) if isinstance(v, tuple) else v for k, v in (item.attributes or {}).items()},
        events=[{"name": e.name, "time_ns": e.timestamp, "attributes": dict(e.attributes or {})} for e in item.events],
    )


class CallbackExporter(SpanExporter):
    """Hand finished spans to a function, for in-process storage and tests."""

    def __init__(self, sink: Any) -> None:
        self._sink = sink

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        self._sink([from_readable(s) for s in spans])
        return SpanExportResult.SUCCESS


def validate_trace(spans: Sequence[SpanRecord]) -> list[str]:
    """Report structural problems without rejecting the trace."""
    issues: list[str] = []
    by_id = {s.span_id: s for s in spans}
    roots = [s for s in spans if s.parent_span_id is None]
    if spans and not roots:
        issues.append("trace has no root span; it may be incomplete")
    if len(roots) > 1:
        issues.append(f"trace has {len(roots)} root spans")
    for item in spans:
        if item.parent_span_id and item.parent_span_id not in by_id:
            issues.append(f"span {item.span_id} ({item.name}) refers to a missing parent")
        if item.category == "model" and not item.attributes.get(sc.REQUEST_MODEL):
            issues.append(f"model span {item.span_id} has no {sc.REQUEST_MODEL}")
        if item.category == "tool" and not item.attributes.get(sc.TOOL_NAME):
            issues.append(f"tool span {item.span_id} has no {sc.TOOL_NAME}")
    for item in spans:
        seen: set[str] = set()
        current: SpanRecord | None = item
        while current is not None:
            if current.span_id in seen:
                issues.append(f"span {item.span_id} is part of a parent cycle")
                break
            seen.add(current.span_id)
            current = by_id.get(current.parent_span_id or "")
    return issues
