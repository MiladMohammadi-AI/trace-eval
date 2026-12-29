# How to measure LLM latency and cost

## Latency

| Metric | What it measures |
|---|---|
| Median and P95 latency | Time for the whole agent run, as a user would wait |
| Time to first token | From sending the request to the first text or tool call |
| Model compute | Time the provider reports for reading the prompt and writing the answer |

The median shows a typical request. P95 shows the slow ones. With 12 cases, P95 is
close to the single slowest case, so read it carefully.

Compare latency only on the same machine and under the same load. If wall-clock
time is far above model compute, you measured a queue. TraceEval refuses to
compare latency in that situation.

The synthetic automation tools sleep for a few milliseconds to look realistic in a
trace. Those delays are simulated.

## Tokens

Token counts come only from the provider. If it reports none, the value is "not
available". A total is also not available when any case is missing, because a
partial sum would look like a saving.

## Cost

Estimated cost is tokens multiplied by the price in `configs/pricing/prices.yaml`.
The price list has a version, which every run records.

An estimate is not a bill. Cached tokens, discounts, retries and rounding can
change what you pay. TraceEval has no connection to billing data, so it never
shows an actual cost. Local models are listed with a price of zero, which leaves
out electricity and hardware.

## Budget

The default budget is zero, and models with a price are refused. See
[Installation](installation.md#hosted-models).
