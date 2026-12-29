<p align="center"><img src="assets/marketing/github-banner.png" alt="TraceEval: Observability and Continuous Evaluation for AI Agents" width="100%"></p>

<p align="center">
<a href="https://github.com/MiladMohammadi-AI/trace-eval/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/MiladMohammadi-AI/trace-eval/actions/workflows/ci.yml/badge.svg?branch=main"></a>
<a href="https://github.com/MiladMohammadi-AI/trace-eval/actions/workflows/agent-quality.yml"><img alt="Agent quality gate" src="https://github.com/MiladMohammadi-AI/trace-eval/actions/workflows/agent-quality.yml/badge.svg?branch=main"></a>
<a href="https://github.com/MiladMohammadi-AI/trace-eval/actions/workflows/docker.yml"><img alt="Container verification" src="https://github.com/MiladMohammadi-AI/trace-eval/actions/workflows/docker.yml/badge.svg?branch=main"></a>
<img alt="Python 3.12+" src="https://img.shields.io/badge/python-3.12%2B-0891b2">
<img alt="OpenTelemetry OTLP over HTTP" src="https://img.shields.io/badge/OpenTelemetry-OTLP%2FHTTP-7c3aed">
<a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-059669"></a>
</p>

**TraceEval traces your AI agent, tests every version against known cases, and
gives CI an exit code when quality drops.** It runs on your machine and needs no paid API.

![A trace, a prompt regression and a failed gate in the dashboard](assets/marketing/demo.gif)

<p align="center"><a href="assets/marketing/demo.mp4">Video</a> · <a href="docs/getting-started.md">Getting started</a> · <a href="docs/results.md">All results</a> · <a href="https://miladmohammadi-ai.github.io/trace-eval/">Documentation</a></p>

## Quick start

You need Python 3.12 and Node.js 22 or newer.

```powershell
git clone https://github.com/MiladMohammadi-AI/trace-eval.git
cd trace-eval
python -m venv .venv
.venv\Scripts\Activate.ps1        # Linux and macOS: source .venv/bin/activate
pip install -c requirements.lock -e .

python examples/customer-support/run.py    # Evaluates three agent versions

cd frontend; npm ci; npm run build; cd ..
traceeval serve                            # http://127.0.0.1:8321
```

## The problem

When a normal service breaks, you get an error. When an AI agent gets worse, you
often get a fluent answer that is wrong.

**Removing the citation rules from a prompt cut citations from 100% to 0%, and nothing crashed.**

I rewrote the prompt of a real local model (`qwen3:4b-instruct`) in a friendlier tone and
dropped its rules. This was a deliberate regression test on 12 held-out questions:

| | Original prompt | Rewritten prompt |
|---|---:|---:|
| Error rate | 0% | 0% |
| Correct facts | 100% | 100% |
| Answers that cite their source | 100% | **0%** |
| Answers accepted by an LLM judge | 67% | **75%** |

Error monitoring saw nothing, and the LLM judge accepted the worse version at least as often. A
simple rule found the problem, and the gate returned exit code 1.

The tone alone was not the cause. In a second test on development and calibration questions, the same friendly
prompt **with** its rules cited a source in 40 of 40 answers, and without them in 0 of 40. [Full analysis](docs/LLM_JUDGE_FAILURE_ANALYSIS.md)

![Comparison of the two prompts in the dashboard](screenshots/regressions.png)

## What it does

- **Trace** agent, model, tool and retrieval steps with OpenTelemetry. Prompts and answers are left out by default.
- **Evaluate** with 13 deterministic checks, and with an LLM judge where rules are not enough.
- **Calibrate** the judge against human labels, collected without showing its scores.
- **Compare** versions case by case, with confidence intervals and an "insufficient evidence" result.
- **Gate** pull requests with versioned limits and clear exit codes.

![Waterfall view of a trace with a failed and repeated tool call](screenshots/trace-waterfall.png)

## Architecture

![TraceEval architecture](assets/marketing/architecture.png)

[Components and design decisions](docs/architecture.md)

## Instrument your agent

```python
import traceeval

traceeval.init(service_name="my-app", endpoint="http://127.0.0.1:8321/v1/traces")

@traceeval.tool("lookup_order")
def lookup_order(order_id: str) -> dict:
    return {"order_id": order_id, "status": "shipped"}

with traceeval.agent_span("support-agent", version="1.4.0"):
    lookup_order("ORD-1001")

traceeval.shutdown()
```

Already using OpenTelemetry? Point your OTLP/HTTP exporter at
`http://127.0.0.1:8321/v1/traces`. You do not need this SDK.

![OpenTelemetry spans of one agent request](assets/marketing/otel-tracing.png)

[Instrumentation guide](docs/instrumentation.md)

## Test it with golden cases

A case describes what must happen, in YAML:

```yaml
- id: su-002
  split: dev
  input: Please refund order ORD-1002, the lamp arrived broken.
  tools: [issue_refund]
  args: {issue_refund: {order_id: ORD-1002}}
  outcome: {refunds: [ORD-1002]}
```

The checks above run automatically. You can add your own:

```python
from traceeval.evaluators.deterministic import Verdict, register

@register("max_length", version="1", applies=lambda case: True)
def max_length(context):
    size = len(context.result.output)
    return Verdict(float(size <= 500), f"The answer has {size} characters.")
```

The included dataset has 76 synthetic cases in development, calibration and
held-out splits. [Build your own](docs/golden-datasets.md)

## Stop regressions in CI

```bash
traceeval run -a configs/agents/support-baseline.yaml -o out/baseline.json
traceeval run -a configs/agents/support-candidate-regressed.yaml -o out/candidate.json
traceeval gate out/candidate.json -b out/baseline.json -c configs/gates/pull-request.yaml
```

```yaml
criteria:
  - {metric: task_success_rate, type: min, value: 0.90}
  - {metric: task_success_rate, type: max_regression, value: 0.05}
  - {metric: error_rate, type: max, value: 0.02}
```

| Exit code | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| Meaning | Pass | Fail | Wrong usage | Missing evidence | Not comparable |

A failed gate blocks merging only if you make the check **required** in your branch
protection rules. [Workflow for GitHub Actions](docs/quality-gates.md)

## Measured results

### Deterministic test agents

These agents are small rule-based programs, not language models. They make the
pipeline testable for free. The regressed versions have shorter tool
descriptions, less retrieval or no retries.

![Task success for three agents and three versions](docs/assets/charts/quality-comparison.png)

All three gates accepted the good version (exit 0) and rejected the regressed one (exit 1).

### Local language model

![Quality before and after a prompt change on a local model](docs/assets/charts/llm-quality.png)

The facts stayed right on every answerable question, so this is not a crash or a wrong
answer. The model stopped following an instruction, and only a check for that instruction shows it.

![Latency per case](docs/assets/charts/latency-distribution.png)

### Is the LLM judge reliable?

No. On 24 held-out answers, half of which break a citation or refusal rule:

| | Violations accepted | Correct answers accepted | Judge calls |
|---|---:|---:|---:|
| Rules | 0 of 12 | 12 of 12 | 0 |
| LLM judge (`phi4-mini`) | **9 of 12** | 8 of 12 | 24 |
| Rules, then judge | 0 of 12 | 10 of 12 | 10 |

![Violations accepted, detected and correct answers accepted for each approach](docs/assets/charts/judge-approaches-heldout.png)

The rules define what counts as a violation here, so their score is perfect by
definition. The useful result is the judge's: it accepted 8 of 10 answers with a
citation and 8 of 10 without, and for 9 of the 10 without it wrote that the source was cited.
For this requirement, adding the judge to the rules brought no measurable benefit. It only
rejected answers that followed the rules and had no failed fact check.

**Independent human agreement has not been measured.** I labelled 24 calibration answers and used ChatGPT for
some of them, so they count as AI-assisted annotation. The judge matched 10 of 24 (Cohen's kappa −0.17) and
the rules matched all 24. This shows consistency with labels that follow the same rule, not accuracy.
[Details](docs/LLM_JUDGE_FAILURE_ANALYSIS.md#agreement-with-ai-assisted-labels)

## Examples

| Example | What goes wrong |
|---|---|
| [Knowledge assistant](examples/knowledge-assistant) | Retrieval returns too little, so answers are incomplete |
| [Customer support](examples/customer-support) | Vague tool descriptions lead to wrong tools |
| [Multi-tool automation](examples/multi-tool-agent) | A short outage stops the workflow |

More ideas: [use cases](docs/use-cases.md)

## Reference

| Command | Purpose |
|---|---|
| `traceeval run` | Run and evaluate an agent |
| `traceeval evaluate` | Evaluate recorded answers again or add a judge |
| `traceeval compare` | Compare two runs |
| `traceeval gate` | Return an exit code for CI |
| `traceeval serve` | Start the API and dashboard |

[CLI](docs/cli.md) · [SDK](docs/sdk.md) · [HTTP API](docs/api.md) · [Latency and cost](docs/latency-and-cost.md)

## Privacy and security

Prompts, answers and tool data are dropped unless you allow them. Known secret
formats and email addresses are redacted. Model reasoning is never stored. The
server listens on your machine only, and any other address requires a token.
[Details and limits](docs/privacy-security.md)

## Limitations

- The dataset is small and synthetic. Good scores here do not predict production quality.
- LLM results come from one 4B model, 12 cases per split and one run per case.
- No independent human labels exist. The 24 published labels were made by one person with some AI help.
- One shared token, no user roles, one SQLite file. It suits one person or a small team.
- The container is tested on GitHub's Linux machines only. macOS has not been tested.

[Full list](docs/limitations.md)

## Project

- **Tests:** `pytest` and `npm test`. See [CONTRIBUTING.md](CONTRIBUTING.md).
- **Method and findings:** [research report](docs/RESEARCH_REPORT.md)
- **Learn the concepts:** [learning guide](docs/LEARNING_GUIDE.md)
- **Plans:** [roadmap](docs/ROADMAP.md) and [changelog](CHANGELOG.md)
- **Security reports:** [SECURITY.md](SECURITY.md)

Maintained by Milad Mohammadi. [MIT license](LICENSE).
