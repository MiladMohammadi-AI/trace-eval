# How to build a golden evaluation dataset

A golden dataset is a fixed set of tasks with known correct behaviour.

## The included dataset

Version 1.0.0 has 76 synthetic cases about a fictional company.

| Suite | Tests | Dev | Calibration | Held-out |
|---|---|---:|---:|---:|
| Knowledge | Question answering, retrieval, refusing unanswerable questions | 12 | 12 | 12 |
| Support | Classification, tool choice, JSON output, error handling | 14 | 0 | 10 |
| Automation | Multi-step workflows, retries, failure handling | 10 | 0 | 6 |

The cases were written by hand for this project. Expected results follow from
the synthetic handbook and the rules of the synthetic tools. They are
specifications, not human ratings.

## A case

```yaml
- id: su-002
  split: dev
  input: Please refund order ORD-1002, the lamp arrived broken.
  tools: [issue_refund]
  args: {issue_refund: {order_id: ORD-1002}}
  fields: {category: refund, resolved: true}
  outcome: {refunds: [ORD-1002]}
```

| Field | Checks |
|---|---|
| `exact` | The output equals this text |
| `facts` | Each entry appears. `a\|b` accepts either. |
| `forbidden` | None of these appear |
| `cites` | These sources are cited, and no unretrieved source is |
| `refuse` | The agent says the answer is not available |
| `tools`, `args` | The right tools, in order, with the right arguments |
| `schema`, `fields` | The JSON shape and values |
| `outcome` | The state of the system afterwards |
| `error: handled` | A tool failed, and the agent still answered |
| `limits` | Maximum steps, tool calls and latency |

`input` and at least one expectation are required. `tags`, `reference` and
`rubric` are for people.

## Three splits

- **Dev** is for daily work and pull request gates. Look at it as often as you like.
- **Calibration** is only for comparing the LLM judge with people.
- **Held-out** is for release decisions.

A held-out case stops being useful once you tune against it. Therefore:

- `traceeval run` refuses the held-out split without `--allow-heldout`, and logs each use.
- The dashboard cannot run it and does not show its content.
- Validation fails if nearly identical inputs appear in two splits.
- A run fails if the prompt contains text from a reserved case.

These controls prevent accidents. Anyone with the repository can still open the file.

## Make your own

1. Copy the directory to a new version, such as `datasets/golden/1.1.0`.
2. Start with real failures, then add ordinary requests and cases the agent should refuse.
3. Prefer expectations a program can check.
4. Run `traceeval dataset validate datasets/golden/1.1.0`.

Never edit a published version. The content hash would change, and older runs
could no longer be compared.
