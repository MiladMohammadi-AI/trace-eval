#!/usr/bin/env bash
# Verify the container from the outside. Needs Docker, curl and an environment with TraceEval installed.
# Usage: scripts/verify_container.sh
set -euo pipefail
cd "$(dirname "$0")/.."

# A separate project name, so the cleanup never touches your own data volume.
export COMPOSE_PROJECT_NAME=traceeval-verify

api=http://127.0.0.1:8321
compose() { docker compose --profile collector "$@"; }
# On GitHub, each result also becomes a public note on the run page.
pass() { echo "PASS $1"; [ -z "${GITHUB_ACTIONS:-}" ] || echo "::notice title=Container check::PASS $1"; }
fail() { echo "FAIL $1"; compose logs --tail 60; exit 1; }
trace_total() { curl --fail --silent "$api/api/traces?limit=1" | python -c "import json, sys; print(json.load(sys.stdin)['total'])"; }

trap 'docker compose --profile collector down --volumes' EXIT

docker compose up --build --detach --wait --wait-timeout 240 || fail "start"
pass "image builds, container starts and reports healthy"

[[ "$(curl --fail --silent "$api/")" == *'<div id="root">'* ]] || fail "dashboard"
pass "dashboard is served"

[ "$(docker compose exec -T traceeval id -u)" = "10001" ] || fail "user"
pass "process does not run as root"

python examples/quickstart/app.py > /dev/null
[ "$(trace_total)" = "1" ] || fail "ingestion"
pass "trace from the host is stored"

code=0
docker compose exec -T traceeval sh -c '
  traceeval run -a configs/agents/support-baseline.yaml -o /tmp/baseline.json &&
  traceeval run -a configs/agents/support-candidate-regressed.yaml -o /tmp/candidate.json || exit 90
  traceeval gate /tmp/candidate.json -b /tmp/baseline.json -c configs/gates/structured-output.yaml
' > /dev/null || code=$?
[ "$code" = "1" ] || fail "gate returned $code instead of 1"
pass "gate rejects the regressed agent inside the container"

before=$(trace_total)
docker compose restart traceeval > /dev/null
docker compose up --detach --wait --wait-timeout 60 || fail "restart"
[ "$(trace_total)" = "$before" ] || fail "persistence"
pass "data survives a restart"

compose up --detach --wait --wait-timeout 120 || fail "collector start"
sed 's#127.0.0.1:8321/v1/traces#127.0.0.1:4318/v1/traces#' examples/quickstart/app.py | python - > /dev/null
for _ in $(seq 20); do
  [ "$(trace_total)" -gt "$before" ] && { pass "trace arrives through the OpenTelemetry Collector"; exit 0; }
  sleep 1
done
fail "collector"
