# Knowledge assistant

Answers employee questions from a small handbook and cites its sources.

**Why it matters.** People act on these answers. An incomplete answer with a
confident tone is worse than "I could not find this".

**How it works.** The question is matched against 18 handbook documents with
BM25. The best matches go to the model, which answers and cites document IDs. If
nothing matches, the assistant must say so.

**What changes.** The regressed version retrieves one document instead of three.

```bash
python examples/knowledge-assistant/run.py    # about 15 seconds
```

## Measured result

Twelve development cases with the deterministic fixture model:

| Version | Change | Task success | Gate exit code |
|---|---|---:|---:|
| 1.0.0 | Three documents | 91.7% | – |
| 1.1.0 | Four documents, titles count twice | 91.7% | 0 |
| 1.2.0 | One document | 75.0% | 1 |

`kn-005` and `kn-006` need two documents, so 1.2.0 loses half of each answer.
Two lost cases out of twelve can happen by chance (p = 0.5). TraceEval therefore
calls the drop **insufficient evidence**, not a regression. The gate still fails.

![Run detail](../../screenshots/run-detail.png)

The same questions were also given to a real local model. See
[the recorded results](../../docs/results.md).

**Limitations.** The handbook is synthetic and small. The fixture model copies
matching sentences and does not understand language. The "good" version did not
improve anything on this split. It only did no harm.
