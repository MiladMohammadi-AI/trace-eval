# How to instrument an AI agent with OpenTelemetry

## With the TraceEval SDK

```python
import traceeval

traceeval.init(service_name="my-app", endpoint="http://127.0.0.1:8321/v1/traces")

@traceeval.tool("lookup_order")
def lookup_order(order_id: str) -> dict:
    return orders.get(order_id)

with traceeval.agent_span("support-agent", version="1.4.0"):
    order = lookup_order("ORD-1001")
    with traceeval.model_span("my-model", provider="my-provider", prompt_version="7") as call:
        reply = client.chat(...)
        traceeval.record_usage(
            call,
            input_tokens=reply.usage.input,
            output_tokens=reply.usage.output,
        )

traceeval.shutdown()  # Sends what is still queued.
```

If the provider does not report tokens, leave them out. TraceEval then shows
"not available" instead of a wrong number.

`@traceeval.tool` works on normal and `async` functions. Exceptions are recorded
on the span and raised again, so your error handling does not change.

## With any OpenTelemetry SDK

You do not need the TraceEval package. Point your exporter at the server:

```bash
export OTEL_EXPORTER_OTLP_TRACES_ENDPOINT=http://127.0.0.1:8321/v1/traces
export OTEL_EXPORTER_OTLP_TRACES_HEADERS="Authorization=Bearer%20$TRACEEVAL_API_TOKEN"
```

Spans that use the GenAI attribute names are recognised as agent, model, tool or
retrieval steps. Other spans are stored and shown as "other".

If your SDK only speaks gRPC, put an OpenTelemetry Collector in between.
`collectors/collector.yaml` is an example. CI sends a trace through it over OTLP/HTTP. gRPC input has not been tested.

## Continue a trace in another service

```python
headers = traceeval.inject_context({})          # Caller
requests.post(url, headers=headers)

context = traceeval.extract_context(request.headers)   # Receiver
with traceeval.span("handle request", context=context):
    ...
```

## Record an evaluation

```python
traceeval.record_evaluation("mentions_order", 1.0, label="pass")
```

This adds an event to the current span.

## Capture prompts and responses

Content is dropped by default. To keep it, allow it on both sides:

```python
traceeval.init("my-app", policy=traceeval.PrivacyPolicy(capture_content=True))
```

Start the server with `TRACEEVAL_CAPTURE_CONTENT=1`. Known secret formats and
email addresses are still redacted. Read
[Privacy and security](privacy-security.md) before you enable this.
