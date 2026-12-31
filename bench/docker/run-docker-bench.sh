#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

echo "[1/4] Starting ClickHouse..."
docker compose up -d clickhouse
until curl -sf http://127.0.0.1:8123/ping >/dev/null; do sleep 1; done

echo "[2/4] Generating 1,000,000 NDJSON logs..."
node ../gen_logs.mjs ../logs_1m.ndjson 1000000

echo "[3/4] Running vein (RowBinary + LZ4) into live ClickHouse..."
curl -sf "http://127.0.0.1:8123/?query=TRUNCATE+TABLE+default.otel_logs"
/usr/bin/time -v ../../bin/vein-native ship ../logs_1m.ndjson \
  --endpoint http://127.0.0.1:8123 \
  --database default --table otel_logs \
  --format rowbinary --compression lz4 \
  --batch-rows 10000 --min-status 400 --min-latency 500 --min-severity error --match-any

echo "[4/4] Verifying row count in ClickHouse:"
curl -sf "http://127.0.0.1:8123/?query=SELECT+count()+FROM+default.otel_logs"
