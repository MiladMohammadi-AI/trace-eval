"""Instrument an independent application and send its traces to TraceEval.

Start the server with `traceeval serve`, then run: python examples/quickstart/app.py
"""

import traceeval

traceeval.init(service_name="weather-app", endpoint="http://127.0.0.1:8321/v1/traces")


@traceeval.tool("get_weather")
def get_weather(city: str) -> dict:
    return {"city": city, "celsius": 21}


with traceeval.agent_span("weather-agent", version="1.0.0") as span:
    weather = get_weather("Lisbon")
    with traceeval.model_span("my-model", provider="my-provider") as call:
        answer = f"It is {weather['celsius']} °C in {weather['city']}."  # Call your model here.
        # Pass only numbers your provider returned, for example:
        # traceeval.record_usage(call, input_tokens=..., output_tokens=...)
    traceeval.record_evaluation("mentions_city", float("Lisbon" in answer), label="pass")
    print(f"Trace: http://127.0.0.1:8321/traces/{span.get_span_context().trace_id:032x}")

traceeval.shutdown()
