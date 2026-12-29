# SDK reference

```python
import traceeval
```

| Function | Purpose |
|---|---|
| `init(service_name, *, endpoint, exporter, headers, policy, resource_attributes, batch, set_global)` | Start tracing. Without `endpoint` or `exporter`, the `OTEL_EXPORTER_OTLP_*` variables apply. |
| `shutdown()` | Send remaining spans and stop |
| `flush()` | Send queued spans now |
| `agent_span(name, *, version, conversation_id, config_hash, correlation_id, context)` | One agent execution |
| `model_span(model, *, provider, prompt_name, prompt_version, temperature, seed, is_fixture)` | One model call |
| `record_usage(span, *, input_tokens, output_tokens, response_model, finish_reason, time_to_first_token_ms)` | Usage reported by the provider |
| `tool_span(name, *, arguments, call_id, attempt)` | One tool call |
| `@tool(name=None)` | Trace a function as a tool |
| `retrieval_span(query, *, top_k)` | One retrieval |
| `span(name, *, kind, attributes, context)` | Any other step |
| `record_evaluation(name, score, *, label, explanation, target)` | Add an evaluation result |
| `inject_context(headers)`, `extract_context(headers)` | Pass a trace between services |

The span functions are context managers that return the OpenTelemetry span.
`set_global=True` also registers the provider for other instrumentation
libraries, whose spans then pass through the same redaction.

## `PrivacyPolicy`

| Field | Default | Meaning |
|---|---|---|
| `capture_content` | `False` | Keep prompts, responses and tool payloads |
| `redact_emails` | `True` | Replace email addresses |
| `sensitive_fields` | empty | More field names to redact |
| `max_value_length` | 4000 | Longer text is cut |

## Evaluation from Python

| Import | Purpose |
|---|---|
| `traceeval.runner.run_evaluation` | Run and evaluate cases |
| `traceeval.regression.compare_runs` | Compare two runs |
| `traceeval.gate.evaluate_gate` | Apply a gate |
| `traceeval.datasets.load_dataset` | Load a dataset |
| `traceeval.judge.Judge` | Judge an answer |

[Agent integration](agent-integration.md) has a complete example.
