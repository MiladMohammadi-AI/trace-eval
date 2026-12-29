# How to evaluate an AI agent workflow automatically

Use a rule whenever a rule can decide. Rules are free, fast and give the same
answer every time.

| Evaluator | Passes when |
|---|---|
| `exact_match` | The output equals the expected text |
| `json_valid` | The output is JSON |
| `json_schema` | The JSON follows its schema |
| `required_fields` | Named fields have the expected values |
| `tool_selection` | The expected tools were called in order, with no extra calls |
| `tool_arguments` | Each expected tool got the right arguments |
| `authorized_tools` | No other tool was called |
| `task_outcome` | The system ended in the expected state |
| `reference_facts` | Required facts appear and forbidden ones do not |
| `citations` | Required sources are cited and none is invented |
| `refusal` | The agent refuses exactly when it should |
| `error_handling` | A tool failed and the agent still answered |
| `execution_limits` | Steps, tool calls and latency are within limits |

Each result has the evaluator's ID and version, a score from 0 to 1, evidence, an
explanation and the time it took. A case succeeds only if every check passes.

If an evaluator itself fails, the check counts as failed. It never counts as a pass.

## Add your own

```python
from traceeval.evaluators.deterministic import Verdict, register

@register("max_length", version="1", applies=lambda case: True)
def max_length(context):
    size = len(context.result.output)
    return Verdict(float(size <= 500), f"The answer has {size} characters.")
```

Raise `version` when you change the logic. Runs that used different evaluator
versions cannot be compared.

## What rules cannot do

`reference_facts` looks for words. It accepts "3 days" in a sentence that is
otherwise wrong, and it can reject a correct paraphrase. `refusal` looks for the
exact sentence the prompt asks for, so a polite refusal in other words fails. Use
an [LLM judge](llm-judge.md) for qualities like these, after you have
[calibrated](judge-calibration.md) it.
