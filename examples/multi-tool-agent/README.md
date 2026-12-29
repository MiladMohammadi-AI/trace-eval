# Multi-tool automation agent

Completes workflows such as "check stock, find the supplier, order more, notify
the team".

**Why it matters.** Tools fail for short moments. An agent that gives up after
the first error leaves a workflow half finished.

**How it works.** The agent plans several tool calls and uses earlier results in
later ones. Some cases inject a temporary or permanent tool failure. The final
state of the synthetic system is checked, not only the text.

**What changes.** The regressed version does not retry a failed tool.

```bash
python examples/multi-tool-agent/run.py    # about 15 seconds
```

## Measured result

Ten development cases with the deterministic fixture model:

| Version | Tool attempts | Task success | Gate exit code |
|---|---:|---:|---:|
| 1.0.0 | 2 | 100% | – |
| 1.1.0 | 3 | 100% | 0 |
| 1.2.0 | 1 | 60% | 1 |

The regressed version also has a **lower** median latency, because it stops early.
A latency chart alone would present this failure as an improvement.

![Trace with a failed and repeated tool call](../../screenshots/trace-waterfall.png)

**Limitations.** Tool delays are simulated, so the times say nothing about real
systems. Failures are injected on purpose.
