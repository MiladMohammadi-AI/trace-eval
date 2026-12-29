# Contributing

## Set up

```bash
python -m venv .venv
.venv/bin/pip install -c requirements.lock -e ".[dev,docs,charts]"   # Windows: .venv\Scripts\pip
cd frontend && npm ci && npm run build
```

## Check your change

```bash
ruff format src tests scripts examples benchmarks experiments
ruff check src tests scripts examples benchmarks experiments
mypy
pytest -n auto
cd frontend && npm test && npm run build
```

## Rules that protect evaluation results

- Raise an evaluator's `version` when its logic changes. Runs with different evaluator versions are not comparable.
- Never edit a published dataset version. Copy it to a new version directory.
- Do not use held-out cases while developing prompts, agents or evaluators.
- Never add labels to the human label store that a person did not make.
- Tests must not call paid services or need a network connection.

Use [Conventional Commits](https://www.conventionalcommits.org), for example `feat: add numeric tolerance evaluator`.
By contributing you agree that your work is released under the MIT license.
