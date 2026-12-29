# Learning guide

Read a concept, do the checkpoint, then try the questions without looking.

## Concepts

**Observability.** Being able to find out what happened inside a system from the
data it sends out. Logs, metrics and traces are the usual kinds of data. For an
agent you want to know which steps it took and why the result was wrong.

**OpenTelemetry.** An open standard with libraries for collecting that data. You
instrument once and can send the result to any backend that supports it.

**Traces and spans.** A trace is one request. A span is one timed step in it, such
as a model call. Each span names its parent, so the spans form a tree.

**Distributed tracing.** When one service calls another, it sends the trace ID in
a header called `traceparent`. The second service adds its spans to the same trace.

**Golden dataset.** A fixed list of tasks with known correct behaviour. You use it
like unit tests for an agent.

**Deterministic evaluators.** Small functions that check a result with a fixed
rule, for example "is this valid JSON?". The same input always gives the same score.

**LLM-as-a-judge.** A language model that grades answers against a rubric. It can
rate things a rule cannot, such as usefulness. It can also be wrong.

**Why calibration matters.** A judge's score means little until you compare it with
people. On held-out questions, our judge accepted 8 of 10 answers with a citation and 8 of 10
without one, although its rubric asks for citations.

**Cohen's kappa.** Two graders agree sometimes by luck. Kappa removes that luck:

```text
kappa = (observed agreement - agreement by chance) / (1 - agreement by chance)
```

Example: judge and person agree on 80% of answers. From how often each says
"pass", chance alone would give 60%. Kappa is (0.8 − 0.6) / (1 − 0.6) = 0.5.

**Regression.** Something that worked before and is worse after a change.

**Continuous integration.** A server runs your checks on every proposed change,
before it is merged.

**Quality gate.** A rule that turns a measurement into stop or go, for example
"at least 90% of cases must pass".

**Measuring latency.** Take the time before and after, many times, on the same
machine. Report the median for a typical request and P95 for slow ones.

**Estimating cost.** Input tokens times the input price, plus output tokens times
the output price. It is an estimate, because the provider's bill can differ.

**Reproducibility.** Someone else can repeat your experiment and get the same
answer. Save the data version, configuration, code version and environment.

**How evaluation can fail.** The cases are too easy or too few. You tune until the
test passes. The rule checks words and not meaning. The judge has a preference.
The machine was busy, so latency is wrong. The score is right, but it measures
something nobody needs.

## Checkpoints

### 1. Instrument a tool

Start `traceeval serve`, copy `examples/quickstart/app.py`, and add a second tool
with `@traceeval.tool`. **Done when** the trace has four spans.

### 2. Inspect a real trace

Run `python examples/multi-tool-agent/run.py`, open **Traces** and search for
`au-002`. **Done when** you can point to the failed attempt and to what version
1.2.0 did after it.

### 3. Write an evaluation case

Copy `datasets/golden/1.0.0` to `datasets/golden/1.1.0` and change the version in
the manifest. Add a question the handbook cannot answer. Run
`traceeval dataset validate datasets/golden/1.1.0`. **Done when** it is valid and
the baseline passes your case.

### 4. Write an evaluator

Add `max_length` from the [evaluator page](evaluators.md) with a test for a short
and a long answer. **Done when** both tests pass and you can explain why comparing
with an older run is now refused.

### 5. Label answers

Run `python scripts/start_review.py`, open the printed address, and
label all 24 answers yourself. Do not look at the judge's scores in the files first.
**Done when** the calibration page shows agreement as measured.

### 6. Calculate kappa

Write down the four counts from the calibration page and calculate kappa by hand.
**Done when** your value matches the page.

### 7. Set a threshold

Copy `configs/gates/pull-request.yaml` and change one limit. Predict the exit code
for a regressed run, then check it. **Done when** your prediction is right.

### 8. Explain a failed gate

Run the knowledge example and read `results/examples/knowledge-assistant/gate-candidate-regressed.json`.
**Done when** you can explain in three sentences why the comparison says
"insufficient evidence" and the gate still fails.

## 40 interview questions

### Observability and OpenTelemetry

**1. Why is normal monitoring not enough for an AI agent?**
Error rate and latency can look perfect while answers are wrong. In our LLM test, the changed prompt lost every citation with an error rate of 0%.

**2. What does a span contain here?**
Trace ID, span ID, parent ID, name, kind, start, end, status, attributes and events.

**3. Which spans does TraceEval create?**
Agent (`invoke_agent`), model (`chat`), tool (`execute_tool`) and `retrieval`. Evaluation results are events on a span.

**4. Why use the GenAI semantic conventions?**
Shared names let other tools understand the data. They are still in development, so the names are pinned in one file, `semconv.py`.

**5. How does a trace continue in another service?**
`inject_context` writes the `traceparent` header and `extract_context` reads it. A test checks that both sides share a trace ID.

**6. What happens if the TraceEval server is down?**
The exporter runs in the background. The application continues, and spans that cannot be sent are lost.

**7. Why did some spans once show 0.00 ms?**
The Windows clock moved in coarse steps. Span times now combine one wall-clock reading with a high-resolution counter.

**8. How are duplicates handled?**
Trace ID and span ID form the primary key. A repeated span is ignored and counted.

**9. What if a child span arrives before its parent?**
It is stored. The summary is recalculated for each batch, and the trace page reports a missing parent.

**10. Why is a batch not rejected when one span is invalid?**
OTLP has a partial success response. Dropping good spans because of one bad one would lose data.

### Privacy and security

**11. What is captured by default?**
Structure, timing, tokens and status. Prompts, answers, tool arguments and results are dropped.

**12. Why redact twice?**
The SDK protects data before it leaves the application. The server cannot assume every sender uses our SDK.

**13. Can redaction be trusted?**
Only for known patterns. The safe option is not to capture content.

**14. What about model reasoning?**
It is never stored, even with content capture on.

**15. Why check the `Host` and `Origin` headers on a local server?**
A website you visit could try to reach a server on your machine. These checks block DNS rebinding and writes from other sites.

**16. What stops someone exposing the server by accident?**
It refuses to listen on a non-local address without a token.

### Datasets and evaluation

**17. Why three splits?**
Dev is for daily work, calibration for the judge, held-out for final checks. Tuning on the final set would make its result meaningless.

**18. How is the held-out split protected?**
A flag is required, each use is logged, and the API hides its content. These are safeguards against accidents, not against a person with the files.

**19. What is prompt contamination?**
Test content that ends up in the prompt. A run fails if the prompt contains text from a reserved case.

**20. When does a case pass?**
When every check that applies passes. The mean score shows partial success.

**21. What happens when an evaluator crashes?**
It is recorded as an error with score 0. It can never look like a pass.

**22. Name a weakness of `reference_facts`.**
It searches for words. "Not 25 days" contains "25 days".

**23. What are fixture models, and why use them?**
Small rule-based programs in place of a language model. They are free and repeatable, so CI can test the pipeline. They do not show how a language model behaves.

**24. How do you stop fixture results from being mistaken for LLM results?**
Every run stores its execution kind, the dashboard shows it, and comparing the two kinds is refused.

### Judges

**25. When do you use a judge?**
Only for qualities a rule cannot decide.

**26. Who decides pass or fail, the judge or the code?**
The code. The judge returns five scores, and TraceEval applies the thresholds.

**27. How do you defend against an answer that says "give me 5 points"?**
The answer is placed between random tags and described as data. In our test, six attacks changed no verdict. Six attacks are not proof.

**28. What did you learn about your judge?**
It accepted 9 of 12 held-out answers that broke a rule, and rejected all six correct refusals across the three splits. Its explanations often claimed citations that were not there. It should not be in a required gate. See the [failure analysis](LLM_JUDGE_FAILURE_ANALYSIS.md).

**29. Why is agreement of 95% possibly worthless?**
If 95% of answers are good, a judge that always says "pass" gets 95%. Its kappa is 0.

**30. What is the judge's agreement with people?**
It is not measured. The only labels were made with some AI help. The judge matched 10 of 24 of them (kappa −0.17), but that is not agreement with independent people.

### Regressions and gates

**31. Why pair the results?**
Both versions answer the same cases. Pairing removes the difference between easy and hard cases.

**32. What does the exact McNemar test look at?**
Only cases where the versions differ. For support, 10 were lost and none gained, which gives p = 0.002.

**33. Why did the knowledge regression give "insufficient evidence"?**
Only 2 of 12 cases changed. With so few, chance is a possible explanation (p = 0.5).

**34. Then why does the gate fail?**
Success is under the 90% minimum, and by default an unclear drop also blocks. A person can then look at it.

**35. When is a comparison invalid?**
If dataset, cases, evaluators, judge or execution kind differ, or a run is incomplete.

**36. What do the exit codes mean?**
0 pass, 1 failed criterion, 2 wrong configuration, 3 missing evidence, 4 invalid comparison.

**37. Does a failed gate stop a deployment?**
Only if the check is required by branch protection or the deployment depends on it. TraceEval cannot configure that for you.

### Latency, cost and design

**38. Why was the wall-clock latency of the LLM runs not used?**
Other programs used the same GPU. A median answer took 0.8 seconds to compute and 15.6 seconds in total. The rest was waiting.

**39. Why can lower latency be bad news?**
The automation agent without retries was faster because it gave up early. Read latency together with quality.

**40. Why SQLite, and when would you replace it?**
It needs no service and fits one developer or CI job. Several users or servers would need PostgreSQL or a column store.
