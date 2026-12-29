"""Developer SDK: a thin, typed layer over the OpenTelemetry tracing API.

import traceeval

traceeval.init(service_name="my-app", endpoint="http://127.0.0.1:8321/v1/traces")

@traceeval.tool("lookup_order")
def lookup_order(order_id: str) -> dict: ...

with traceeval.agent_span("support-agent", version="1.2.0"):
    lookup_order("A-1001")
"""

from __future__ import annotations

import functools
import inspect
import json
import time
from collections.abc import Callable, Iterator, Mapping, MutableMapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, ParamSpec, TypeVar, cast

from opentelemetry import propagate, trace
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import Event, ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    SimpleSpanProcessor,
    SpanExporter,
    SpanExportResult,
)
from opentelemetry.trace import Span, SpanKind, Status, StatusCode

from traceeval import semconv as sc
from traceeval.privacy import PrivacyPolicy

P = ParamSpec("P")
R = TypeVar("R")

_provider: TracerProvider | None = None
_policy = PrivacyPolicy()
_muted: ContextVar[bool] = ContextVar("traceeval_muted", default=False)
# The Windows wall clock can tick as slowly as every 1 to 15 ms. Adding a high-resolution
# counter to one wall-clock reading keeps short spans measurable and correctly ordered.
_clock_offset = time.time_ns() - time.perf_counter_ns()


def _now() -> int:
    return _clock_offset + time.perf_counter_ns()


@contextmanager
def muted() -> Iterator[None]:
    """Record nothing inside this block. Used for warm-up calls."""
    token = _muted.set(True)
    try:
        yield
    finally:
        _muted.reset(token)


class RedactingExporter(SpanExporter):
    """Apply the privacy policy to every span, including third-party ones."""

    def __init__(self, inner: SpanExporter, policy: PrivacyPolicy) -> None:
        self._inner = inner
        self._policy = policy

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        return self._inner.export([self._clean(s) for s in spans])

    def shutdown(self) -> None:
        self._inner.shutdown()

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return self._inner.force_flush(timeout_millis)

    def _clean(self, span: ReadableSpan) -> ReadableSpan:
        status = span.status
        if status.description:
            status = Status(status.status_code, self._policy.text(status.description))
        return ReadableSpan(
            name=self._policy.text(span.name),
            context=span.context,
            parent=span.parent,
            resource=Resource(self._policy.attributes(span.resource.attributes), span.resource.schema_url),
            attributes=self._policy.attributes(span.attributes),
            events=[Event(e.name, self._policy.attributes(e.attributes), e.timestamp) for e in span.events],
            links=span.links,
            kind=span.kind,
            instrumentation_scope=span.instrumentation_scope,
            status=status,
            start_time=span.start_time,
            end_time=span.end_time,
        )


def init(
    service_name: str,
    *,
    endpoint: str | None = None,
    exporter: SpanExporter | None = None,
    headers: Mapping[str, str] | None = None,
    policy: PrivacyPolicy | None = None,
    resource_attributes: Mapping[str, str] | None = None,
    batch: bool = True,
    set_global: bool = False,
) -> TracerProvider:
    """Configure tracing. Calling it again replaces the previous configuration.

    With neither ``exporter`` nor ``endpoint``, the standard ``OTEL_EXPORTER_OTLP_*``
    environment variables apply. ``set_global`` also registers the provider for other
    OpenTelemetry instrumentations; OpenTelemetry allows that only once per process.
    """
    global _provider, _policy, _clock_offset
    _clock_offset = time.time_ns() - time.perf_counter_ns()
    if _provider is not None:
        _provider.shutdown()
    _policy = policy or PrivacyPolicy()
    target = exporter or OTLPSpanExporter(endpoint=endpoint, headers=dict(headers) if headers else None)
    provider = TracerProvider(resource=Resource.create({"service.name": service_name, **(resource_attributes or {})}))
    safe = RedactingExporter(target, _policy)
    provider.add_span_processor(BatchSpanProcessor(safe) if batch else SimpleSpanProcessor(safe))
    if set_global:
        trace.set_tracer_provider(provider)
    _provider = provider
    return provider


def shutdown() -> None:
    """Flush pending spans and stop exporting."""
    global _provider
    if _provider is not None:
        _provider.shutdown()
        _provider = None


def flush() -> bool:
    return _provider.force_flush() if _provider is not None else True


def _tracer() -> trace.Tracer:
    if _muted.get():
        return trace.NoOpTracer()
    if _provider is not None:
        return _provider.get_tracer("traceeval")
    return trace.get_tracer("traceeval")


def _encode(value: Any) -> Any:
    """Encode structured values as JSON strings for stable storage and display."""
    if isinstance(value, bool | int | float | str):
        return value
    if isinstance(value, list | tuple) and all(isinstance(v, str) for v in value):
        return list(value)
    # Redact while the structure is intact: key names are lost once it is a string.
    return json.dumps(_policy.value(value), ensure_ascii=False, default=str)


def set_attributes(span: Span, attributes: Mapping[str, Any]) -> None:
    """Set attributes, skipping ``None`` so unknown values stay absent."""
    for key, value in attributes.items():
        if value is not None:
            span.set_attribute(key, _encode(value))


@contextmanager
def span(
    name: str,
    *,
    kind: SpanKind = SpanKind.INTERNAL,
    attributes: Mapping[str, Any] | None = None,
    context: Context | None = None,
) -> Iterator[Span]:
    """Start a span and record any exception as an error status."""
    current = _tracer().start_span(name, context=context, kind=kind, start_time=_now())
    set_attributes(current, attributes or {})
    try:
        with trace.use_span(current, end_on_exit=False, record_exception=False, set_status_on_exception=False):
            yield current
    except Exception as error:
        mark_error(current, error)
        raise
    finally:
        current.end(_now())


def mark_error(current: Span, error: BaseException | str, error_type: str | None = None) -> None:
    kind = error_type or (type(error).__name__ if isinstance(error, BaseException) else "error")
    current.set_attribute(sc.ERROR_TYPE, kind)
    current.set_status(Status(StatusCode.ERROR, _policy.text(str(error))))
    current.add_event("exception", {"exception.type": kind, "exception.message": _policy.text(str(error))}, _now())


@contextmanager
def agent_span(
    name: str,
    *,
    version: str | None = None,
    conversation_id: str | None = None,
    config_hash: str | None = None,
    correlation_id: str | None = None,
    context: Context | None = None,
) -> Iterator[Span]:
    with span(
        f"invoke_agent {name}",
        context=context,
        attributes={
            sc.OPERATION: "invoke_agent",
            sc.KIND: "agent",
            sc.AGENT_NAME: name,
            sc.AGENT_VERSION: version,
            sc.CONVERSATION_ID: conversation_id,
            sc.CONFIG_HASH: config_hash,
            sc.CORRELATION_ID: correlation_id,
        },
    ) as current:
        yield current


@contextmanager
def model_span(
    model: str,
    *,
    provider: str,
    prompt_name: str | None = None,
    prompt_version: str | None = None,
    temperature: float | None = None,
    seed: int | None = None,
    is_fixture: bool = False,
) -> Iterator[Span]:
    with span(
        f"chat {model}",
        kind=SpanKind.INTERNAL if is_fixture else SpanKind.CLIENT,
        attributes={
            sc.OPERATION: "chat",
            sc.KIND: "model",
            sc.PROVIDER: provider,
            sc.REQUEST_MODEL: model,
            sc.PROMPT_NAME: prompt_name,
            sc.PROMPT_VERSION: prompt_version,
            sc.REQUEST_TEMPERATURE: temperature,
            sc.REQUEST_SEED: seed,
            sc.FIXTURE: is_fixture,
        },
    ) as current:
        yield current


def record_usage(
    current: Span,
    *,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    response_model: str | None = None,
    finish_reason: str | None = None,
    time_to_first_token_ms: float | None = None,
) -> None:
    """Record usage reported by the provider. Leave unknown values as ``None``."""
    set_attributes(
        current,
        {
            sc.INPUT_TOKENS: input_tokens,
            sc.OUTPUT_TOKENS: output_tokens,
            sc.RESPONSE_MODEL: response_model,
            sc.FINISH_REASONS: [finish_reason] if finish_reason else None,
            sc.TIME_TO_FIRST_CHUNK: (None if time_to_first_token_ms is None else time_to_first_token_ms / 1000),
        },
    )


@contextmanager
def tool_span(
    name: str, *, arguments: Any = None, call_id: str | None = None, attempt: int | None = None
) -> Iterator[Span]:
    with span(
        f"execute_tool {name}",
        attributes={
            sc.OPERATION: "execute_tool",
            sc.KIND: "tool",
            sc.TOOL_NAME: name,
            sc.TOOL_TYPE: "function",
            sc.TOOL_CALL_ID: call_id,
            sc.TOOL_ARGUMENTS: arguments,
            sc.TOOL_ATTEMPT: attempt,
        },
    ) as current:
        yield current


@contextmanager
def retrieval_span(query: str, *, top_k: int) -> Iterator[Span]:
    with span(
        "retrieval",
        attributes={
            sc.OPERATION: "retrieval",
            sc.KIND: "retrieval",
            sc.RETRIEVAL_TOP_K: top_k,
            sc.RETRIEVAL_QUERY: query,
        },
    ) as current:
        yield current


def tool(name: str | None = None) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Trace a sync or async function as a tool execution."""

    def decorate(function: Callable[P, R]) -> Callable[P, R]:
        label = name or function.__name__
        signature = inspect.signature(function)

        def bound(args: tuple[Any, ...], kwargs: dict[str, Any]) -> dict[str, Any]:
            try:
                return dict(signature.bind_partial(*args, **kwargs).arguments)
            except TypeError:
                return {}

        if inspect.iscoroutinefunction(function):

            @functools.wraps(function)
            async def async_wrapper(*args: P.args, **kwargs: P.kwargs) -> Any:
                with tool_span(label, arguments=bound(args, kwargs)) as current:
                    result = await function(*args, **kwargs)
                    set_attributes(current, {sc.TOOL_RESULT: result})
                    return result

            return cast(Callable[P, R], async_wrapper)

        @functools.wraps(function)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            with tool_span(label, arguments=bound(args, kwargs)) as current:
                result = function(*args, **kwargs)
                set_attributes(current, {sc.TOOL_RESULT: result})
                return result

        return wrapper

    return decorate


def record_evaluation(
    name: str,
    score: float,
    *,
    label: str | None = None,
    explanation: str | None = None,
    target: Span | None = None,
) -> None:
    """Attach a ``gen_ai.evaluation.result`` event to the current or given span."""
    attributes: dict[str, Any] = {sc.EVALUATION_NAME: name, sc.EVALUATION_SCORE: float(score)}
    if label:
        attributes[sc.EVALUATION_LABEL] = label
    if explanation:
        attributes[sc.EVALUATION_EXPLANATION] = _policy.text(explanation)
    (target or trace.get_current_span()).add_event(sc.EVALUATION_EVENT, attributes, _now())


def inject_context(headers: MutableMapping[str, str]) -> MutableMapping[str, str]:
    """Add W3C ``traceparent`` headers for an outgoing request."""
    propagate.inject(headers)
    return headers


def extract_context(headers: Mapping[str, str]) -> Context:
    """Read W3C trace context from incoming headers."""
    return propagate.extract(dict(headers))
