#!/usr/bin/env bash
# Start the demo as a user would, and check that the sample app's logs reach ClickHouse with secrets masked.
set -euo pipefail
cd "$(dirname "$0")/.."
compose=(docker compose -p chvein-demo-test -f deploy/docker-compose.yml "$@")
trap '"${compose[@]}" down -v --timeout 5' EXIT

query() {
  "${compose[@]}" exec -T clickstack curl -sf 'http://localhost:8123/' --data-binary "$1"
}

"${compose[@]}" up -d --quiet-pull
rows=0
for _ in $(seq 60); do
  rows="$(query 'SELECT count() FROM default.otel_logs')"
  [ "$rows" -ge 50 ] && break
  sleep 1
done
leaks="$(query "SELECT count() FROM default.otel_logs WHERE concat(Body, toString(LogAttributes)) LIKE '%@example.com%'")"
masked="$(query "SELECT count() FROM default.otel_logs WHERE Body LIKE '%[REDACTED]%'")"
echo "rows=$rows masked=$masked leaks=$leaks"
if [ "$rows" -lt 50 ] || [ "$masked" -eq 0 ] || [ "$leaks" -ne 0 ]; then
  "${compose[@]}" logs --tail 50 chvein sample-app
  exit 1
fi
