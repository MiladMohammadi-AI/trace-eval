# CLI reference

Run commands from the repository root. Add `--help` to any command for every option.

| Command | Purpose |
|---|---|
| `traceeval run -a AGENT` | Run an agent on a dataset and evaluate it |
| `traceeval evaluate RUN` | Evaluate recorded answers again, or add a judge |
| `traceeval compare BASELINE CANDIDATE` | Compare two runs |
| `traceeval gate CANDIDATE -b BASELINE -c GATE` | Apply a quality gate |
| `traceeval report RUN` | Show a run as Markdown |
| `traceeval import FILES` | Load saved runs, comparisons or gate decisions into the database |
| `traceeval serve` | Start the API and dashboard |
| `traceeval dataset validate [DIR]` | Validate a dataset |
| `traceeval dataset export FILE` | Save all cases as JSON Lines |
| `traceeval traces export FILE` | Save redacted traces |
| `traceeval traces purge --older-than-days N` | Delete old traces |

## Useful options

| Option | Commands | Meaning |
|---|---|---|
| `-o FILE` | most | Save the result. `compare` accepts `.json` and `.md`. |
| `--split dev\|calibration\|heldout` | run | Which cases to use |
| `--allow-heldout` | run | Required for the held-out split, and logged |
| `--repeats N` | run | Run each case several times |
| `--judge FILE` | run, evaluate | Add an LLM judge |
| `--budget USD` | run, evaluate | Approved spend, 0 by default |
| `--capture-content` | run | Keep prompts and responses in traces |
| `--db FILE` | most | Database, also set by `TRACEEVAL_DB` |

Run files always contain the agent's full answers. Traces do not, unless you ask
for them. Treat run files as sensitive when your cases are.

## Exit codes

| Code | Meaning |
|---:|---|
| 0 | Success, or the gate passed |
| 1 | The gate failed |
| 2 | Wrong usage, invalid configuration or refused budget |
| 3 | A result file is missing or invalid |
| 4 | The runs cannot be compared |

`traceeval compare` returns 0 even when it finds a regression. Use `gate` to fail a build.
