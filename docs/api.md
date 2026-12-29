# API reference

The server listens on `http://127.0.0.1:8321`. The machine-readable description
is at `/api/openapi.json`.

If `TRACEEVAL_API_TOKEN` is set, send `Authorization: Bearer <token>` with every
request except `/healthz`.

## Ingestion

| Method | Path | Purpose |
|---|---|---|
| POST | `/v1/traces` | OTLP traces as `application/x-protobuf` or `application/json`, optionally gzipped |

## Traces

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/traces` | List. Filters: `search`, `status`, `agent`, `run_id`, `min_duration_ms`, `limit`, `offset` |
| GET | `/api/traces/{id}` | One trace with spans and problems |
| GET | `/api/traces/{id}/export` | Download as JSON |
| DELETE | `/api/traces/{id}` | Delete |

## Evaluation

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/agents`, `/api/evaluators` | What can be run |
| GET, POST | `/api/runs` | List runs, or start one |
| GET | `/api/runs/{id}`, `/api/runs/{id}/status` | Results and progress |
| GET, POST | `/api/comparisons` | List or create |
| GET, POST | `/api/gates` | Configurations and decisions, or apply a gate |

```bash
curl -X POST http://127.0.0.1:8321/api/runs \
  -H "Content-Type: application/json" \
  -d '{"agent": "support-baseline", "split": "dev"}'
```

One evaluation runs at a time; another request gets 409. The API always uses a
budget of zero and cannot run held-out cases.

## People and datasets

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/annotation/items?reviewer=NAME` | Answers to label |
| POST | `/api/annotation/labels` | Save a label |
| GET | `/api/annotation/export` | Download labels |
| GET | `/api/calibration` | Agreement with the judge |
| GET | `/api/datasets`, `/api/datasets/{version}` | Inspect datasets |
| GET | `/api/datasets/{version}/export` | Download without held-out cases |
| POST | `/api/datasets/validate`, `/api/datasets/import` | Check or add a version |

## System

`GET /api/overview`, `/api/resources`, `/api/health` and `/healthz`.

Errors are JSON with a `detail` field. Common codes are 401 (token), 404, 409
(conflict), 413 (too large) and 422 (invalid input).
