# Installation

## Requirements

| Software | Version | Needed for |
|---|---|---|
| Python | 3.12 or 3.13 | Everything. Tested on 3.12. |
| Node.js | 22 or newer | Building the dashboard |
| Docker | Compose v2 | Container setup only |
| Ollama | Any current version | Evaluating a local language model |

Exact Python versions are in `requirements.lock`, and dashboard versions are in
`frontend/package-lock.json`.

## Native installation

Follow steps 1 and 4 of [Getting started](getting-started.md). If PowerShell
blocks the activation script, call `.venv\Scripts\traceeval.exe` directly.

For development tools, tests, charts and documentation:

```bash
pip install -c requirements.lock -e ".[dev,docs,charts]"
```

## Docker

```bash
docker compose up --build
```

Open <http://127.0.0.1:8321>. The port is published on your machine only. To
also start an OpenTelemetry Collector and Jaeger:

```bash
docker compose --profile collector up --build
```

!!! note
    The container setup has not been run on the maintainer's machine, which has
    no Docker. The *Container verification* workflow builds it on GitHub and runs
    `scripts/verify_container.sh`, which you can also run yourself. The workflow has not run yet.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `TRACEEVAL_DB` | `data/traceeval.db` | SQLite file |
| `TRACEEVAL_API_TOKEN` | none | Token required by every API and ingestion request |
| `TRACEEVAL_CAPTURE_CONTENT` | off | Keep prompts and responses that senders include |
| `TRACEEVAL_RETENTION_DAYS` | 30 | Older traces are deleted when the server starts. 0 keeps everything. |
| `TRACEEVAL_ALLOWED_HOSTS` | localhost names | Accepted `Host` headers, separated by commas |
| `TRACEEVAL_ROOT` | current directory | Folder with `configs` and `datasets` |
| `TRACEEVAL_STATIC` | `frontend/dist` | Built dashboard |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Local model server |

SQLite needs no setup. PostgreSQL is not supported.

## Local language model

```bash
ollama pull qwen3:4b-instruct
ollama pull phi4-mini:3.8b
traceeval run -a configs/agents/knowledge-llm-baseline.yaml --judge configs/judges/grounded-answer.yaml
```

Both models fit one at a time in 6 GB of GPU memory.

## Hosted models

No hosted model is configured, and the budget is zero. To use one:

1. Add its price to `configs/pricing/prices.yaml`, from the provider's own page.
2. Create an agent configuration with `provider: openai_compatible`, `base_url` and `api_key_env`.
3. Set the key in that environment variable. Never write it in a file.
4. Approve an amount: `traceeval run -a my-agent.yaml --budget 1.50`.

The run stops when estimated spend passes the budget. The check happens after
each case, so the last case can go over it.

## Troubleshooting

| Problem | Solution |
|---|---|
| The page says the dashboard is not built | Run `npm ci` and `npm run build` in `frontend`, then restart |
| `refusing to bind 0.0.0.0` | Set `TRACEEVAL_API_TOKEN` first |
| `Invalid host header` | Add the name you use to `TRACEEVAL_ALLOWED_HOSTS` |
| `cannot reach Ollama` | Start Ollama and check `ollama list` |
| `file not found: configs/...` | Run commands from the repository root |
| LLM latency looks far too high | Another program may be using the GPU. See [Latency and cost](latency-and-cost.md). |
