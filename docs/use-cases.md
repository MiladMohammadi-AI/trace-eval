# Use cases

These are situations TraceEval is built for. They are not customer stories.

**Changing a prompt.** Run both versions on the same cases. The comparison shows
which answers changed and which checks failed.

**Upgrading a model.** Evaluate the new model before you switch. Quality, tokens
and latency appear next to each other.

**Finding out why an agent failed.** Open the trace. The waterfall shows which
model call, tool or retrieval step went wrong, and what was retried.

**Reviewing agent changes in a pull request.** Add the
[quality gate](quality-gates.md) as a required check. The reviewer sees the
result table in the job summary.

**Deciding whether to trust an LLM judge.** Let people label the same answers
without seeing the judge's scores, then [measure the agreement](judge-calibration.md).

**Watching spending.** Tokens, model calls and estimated cost are recorded for
each run, and paid models are refused until you set a budget.

## When to use something else

- You need shared access for a team with roles and an audit log.
- You have millions of traces per day. SQLite on one machine is not built for that.
- You need logs, metrics and alerts for infrastructure. Use a general observability platform next to TraceEval.
