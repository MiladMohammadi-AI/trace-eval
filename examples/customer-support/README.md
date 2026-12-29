# Customer support agent

Classifies a request, calls one tool and returns a JSON result.

**Why it matters.** The wrong tool has consequences. Refunding an order when the
customer asked where it is costs money.

**How it works.** The model sees six tools and picks one. Arguments are validated
before the tool runs. The answer must follow a JSON schema. Every case starts
with fresh synthetic orders and accounts.

**What changes.** The regressed version shortens each tool description to two or
three words, such as "Account tool."

```bash
python /run.py    # about 15 seconds
```

## Measured result

Fourteen development cases with the deterministic fixture model:

| Version | Change | Task success | Gate exit code |
|---|---|---:|---:|
| 1.0.0 | Clear tool descriptions | 100% | – |
| 1.1.0 | One clearer description | 100% | 0 |
| 1.2.0 | Two-word descriptions | 28.6% | 1 |

Ten of fourteen cases were lost and none gained (exact McNemar p = 0.002).

![Comparison of versions 1.0.0 and 1.2.0](../../screenshots/regression-support.png)

**Limitations.** The fixture chooses a tool by comparing words, so it is more
sensitive to descriptions than a language model may be. The result shows that
the gate catches the failure. It does not measure how a language model would
react. All customers and orders are invented.
