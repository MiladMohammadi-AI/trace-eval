# Getting started

You need Python 3.12 or newer, and Node.js 22 or newer to build the dashboard.
[Installation](installation.md) covers Docker and optional parts.

## 1. Install

Windows (PowerShell):

```powershell
git clone https://github.com/MiladMohammadi-AI/trace-eval.git
cd trace-eval
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -c requirements.lock -e .
```

On Linux or macOS, activate with `source .venv/bin/activate` instead.

## 2. Evaluate two versions of an agent

```bash
traceeval run -a configs/agents/support-baseline.yaml -o out/baseline.json
traceeval run -a configs/agents/support-candidate-regressed.yaml -o out/candidate.json
```

These agents use a deterministic fixture instead of a language model, so the
result is the same on every machine. The candidate has worse tool descriptions.

## 3. Apply a quality gate

```bash
traceeval gate out/candidate.json -b out/baseline.json -c configs/gates/structured-output.yaml
echo $?    # PowerShell: $LASTEXITCODE
```

The exit code is 1, because the candidate chooses the wrong tool in 10 of 14 cases.

## 4. Open the dashboard

```bash
cd frontend && npm ci && npm run build && cd ..
traceeval serve
```

Open <http://127.0.0.1:8321>. Your runs and their traces are already there.

## 5. Trace your own code

With the server running:

```bash
python examples/quickstart/app.py
```

The script prints a link to its trace. Continue with the
[instrumentation guide](instrumentation.md).
