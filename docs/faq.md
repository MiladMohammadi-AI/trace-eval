# FAQ

**Do I need a paid API?**
No. The examples use deterministic fixtures, and local models work through Ollama.

**Do I have to use the TraceEval SDK?**
No. Any OpenTelemetry SDK that can send OTLP over HTTP works.

**Can I use it with LangChain, LlamaIndex or another framework?**
Yes, if the framework or an instrumentation library emits OpenTelemetry spans.
This has not been tested with specific frameworks.

**Is it a replacement for Jaeger or Grafana Tempo?**
No. They are built for large volumes from many services. TraceEval is built for
evaluating agents. A Collector can send the same traces to both.

**Why did my gate fail when the result says "insufficient evidence"?**
The candidate was worse than the limit, but there were too few changed cases to be
sure. Add cases, or set `on_insufficient: warn`.

**Why is a token count "not available"?**
The provider did not report it for every case. TraceEval does not guess.

**Why is there no latency comparison for my LLM run?**
The machines differed, or the model server was busy with other work.

**Can an LLM judge decide my gate?**
Yes, `judge_pass_rate` can be a `min` criterion. Calibrate the judge first.

**Does a passing gate mean my agent is safe to deploy?**
No. It means the tested cases met your limits.
