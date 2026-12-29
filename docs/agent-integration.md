# Agent integration

There are two ways to evaluate your own agent.

## Evaluate from Python

Any object with a `run(text, correlation_id=...)` method that returns an
`AgentResult` can be evaluated:

```python
from traceeval.agents import AgentResult, ToolCallRecord, load_agent_config
from traceeval.costs import Budget, load_prices
from traceeval.datasets import load_dataset
from traceeval.runner import run_evaluation

class MyAgent:
    def run(self, text, *, correlation_id=None):
        answer = my_application(text)
        return AgentResult(
            output=answer.text,
            tool_calls=[ToolCallRecord(name=t.name, arguments=t.args) for t in answer.tools],
        )

record = run_evaluation(
    load_agent_config("my-agent.yaml"),   # Describes the version being tested.
    load_dataset("datasets/my-dataset/1.0.0"),
    budget=Budget(0, load_prices("configs/pricing/prices.yaml")),
    agent=MyAgent(),
)
open("run.json", "w", encoding="utf-8").write(record.model_dump_json())
```

Then use `traceeval compare` and `traceeval gate` on the saved files.

The configuration file is how TraceEval knows what changed. Keep the model,
prompt and settings in it equal to what your application really uses.

## Use the built-in agent loop

For prompt and retrieval experiments, write only a configuration file:

```yaml
name: my-assistant
version: 1.1.0
suite: knowledge
model: {provider: ollama, id: "qwen3:4b-instruct"}
prompt: {name: assistant, version: "2", file: ../prompts/assistant-v2.md}
retrieval: {top_k: 4, min_score: 0.05, title_weight: 2}
```

## Versions

Each run stores a content hash of the whole configuration and one for each part:
model, parameters, prompt, retrieval, tools and retry policy. Comparing two runs
shows exactly which settings changed.

A hash proves which configuration was requested. It does not prove that a hosted
model stayed the same. For Ollama, the digest of the local weights is stored too.
