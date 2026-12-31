#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CHVEIN="${CHVEIN_BIN:-${ROOT_DIR}/bin/chvein-generic}"
CH_URL="${CHVEIN_TEST_CH_URL:-${CLICKHOUSE_URL:-http://127.0.0.1:8123}}"
SMOKE_DB="${CHVEIN_SMOKE_DB:-chvein_smoke}"
SMOKE_TABLE="otel_logs"
SERVE_PORT="${CHVEIN_SMOKE_PORT:-14328}"

ch_sql() {
  curl -fsS -X POST "${CH_URL}/" --data-binary "$1"
}

TMP_DIR="$(mktemp -d)"
SERVE_PID=""

cleanup() {
  if [ -n "${SERVE_PID}" ] && kill -0 "${SERVE_PID}" 2>/dev/null; then
    kill -9 "${SERVE_PID}" 2>/dev/null || true
  fi
  rm -rf "${TMP_DIR}"
  ch_sql "DROP DATABASE IF EXISTS ${SMOKE_DB}" >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo "==> Smoke test using CHVEIN=${CHVEIN} CH_URL=${CH_URL} DB=${SMOKE_DB}"
ch_sql "CREATE DATABASE IF NOT EXISTS ${SMOKE_DB}" >/dev/null

# 1. check-config (positive + negative)
"${CHVEIN}" check-config --config "${ROOT_DIR}/deploy/chvein.toml.example"
if "${CHVEIN}" check-config --config "${TMP_DIR}/missing.toml" 2>/dev/null; then
  echo "FAIL: check-config accepted missing TOML file" >&2
  exit 1
fi
echo "[PASS] 1. chvein check-config validated deploy/chvein.toml.example and rejected missing TOML"

# 2. Quickstart path: chvein init (ClickStack 16-col table, default schema)
"${CHVEIN}" init --endpoint "${CH_URL}" --database "${SMOKE_DB}" --table "${SMOKE_TABLE}"
EXISTS="$(ch_sql "EXISTS TABLE ${SMOKE_DB}.${SMOKE_TABLE}")"
if [ "${EXISTS}" != "1" ]; then
  echo "FAIL: table ${SMOKE_DB}.${SMOKE_TABLE} was not created" >&2
  exit 1
fi
echo "[PASS] 2. chvein init created ClickStack 16-col table ${SMOKE_DB}.${SMOKE_TABLE}"

# 3. Quickstart ship fixture (default ClickStack schema + filter + PII/api_key redaction + /tmp state)
"${CHVEIN}" ship "${ROOT_DIR}/test/fixtures/smoke.ndjson" \
  --endpoint "${CH_URL}" --database "${SMOKE_DB}" --table "${SMOKE_TABLE}" \
  --format rowbinary --compression lz4 \
  --checkpoint "${TMP_DIR}/ckpt.json" --dlq "${TMP_DIR}/dlq" \
  --min-status 400 --min-latency 500 --min-severity error --match-any

CNT="$(ch_sql "SELECT count() FROM ${SMOKE_DB}.${SMOKE_TABLE}")"
if [ "${CNT}" != "4" ]; then
  echo "FAIL: expected 4 filtered rows from smoke.ndjson, got ${CNT}" >&2
  exit 1
fi
DROPPED_PRESENT="$(ch_sql "SELECT count() FROM ${SMOKE_DB}.${SMOKE_TABLE} WHERE Body LIKE '%drop-me-%'")"
if [ "${DROPPED_PRESENT}" != "0" ]; then
  echo "FAIL: filtered-out INFO rows landed in ClickHouse (${DROPPED_PRESENT})" >&2
  exit 1
fi
RAW_PII="$(ch_sql "SELECT count() FROM ${SMOKE_DB}.${SMOKE_TABLE} WHERE Body LIKE '%alice@secret.io%' OR Body LIKE '%bob@corp.example%' OR Body LIKE '%tok_supersecret123%' OR Body LIKE '%sk_live_999999%'")"
if [ "${RAW_PII}" != "0" ]; then
  echo "FAIL: unredacted PII/secret leaked into ClickHouse (${RAW_PII})" >&2
  exit 1
fi
REJECTED="$(find "$TMP_DIR/dlq" -name '*.rejected' | wc -l)"
if [ "$REJECTED" != "1" ]; then
  echo "FAIL: expected malformed fixture line in DLQ, found $REJECTED rejected file(s)" >&2
  exit 1
fi
echo "[PASS] 3. chvein ship fixture: 4/9 valid rows kept, 5 INFO dropped, 1 malformed line saved to DLQ, PII & api_key= redacted"

# 4. ship via stdin
printf '%s\n%s\n' \
  '{"ts":1767170400010,"level":"error","service":"stdin-svc","trace_id":"tr-stdin-1","status":503,"latency_ms":100,"user_email":"carol@stdin.io","path":"/s1","msg":"stdin row 1 user=carol@stdin.io"}' \
  '{"ts":1767170400011,"level":"error","service":"stdin-svc","trace_id":"tr-stdin-2","status":500,"latency_ms":100,"user_email":"dan@stdin.io","path":"/s2","msg":"stdin row 2"}' \
  | "${CHVEIN}" ship - --endpoint "${CH_URL}" --database "${SMOKE_DB}" --table "${SMOKE_TABLE}" --format rowbinary --compression lz4

STDIN_CNT="$(ch_sql "SELECT count() FROM ${SMOKE_DB}.${SMOKE_TABLE} WHERE ServiceName = 'stdin-svc'")"
STDIN_PII="$(ch_sql "SELECT count() FROM ${SMOKE_DB}.${SMOKE_TABLE} WHERE Body LIKE '%carol@stdin.io%'")"
if [ "${STDIN_CNT}" != "2" ] || [ "${STDIN_PII}" != "0" ]; then
  echo "FAIL: stdin ship expected 2 rows & 0 PII leaks, got rows=${STDIN_CNT} pii=${STDIN_PII}" >&2
  exit 1
fi
echo "[PASS] 4. chvein ship stdin (-): 2 rows committed & PII redacted"

# 5. chvein serve: /healthz, /readyz, OTLP JSON, OTLP Protobuf+Gzip, /metrics, SIGTERM drain (with long flush_ms)
SERVE_TABLE="serve_otel_logs"
SERVE_LOG="${TMP_DIR}/serve.log"
"${CHVEIN}" serve \
  --listen="127.0.0.1:${SERVE_PORT}" \
  --endpoint="${CH_URL}" --database="${SMOKE_DB}" --table="${SERVE_TABLE}" \
  --format=rowbinary --compression=lz4 \
  --batch-rows=50000 --flush-ms=60000 --create-table \
  >"${SERVE_LOG}" 2>&1 &
SERVE_PID=$!

for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:${SERVE_PORT}/healthz" >/dev/null 2>&1; then
    break
  fi
  sleep 0.1
done

curl -fsS "http://127.0.0.1:${SERVE_PORT}/healthz" >/dev/null
curl -fsS "http://127.0.0.1:${SERVE_PORT}/readyz" >/dev/null

# POST OTLP JSON + OTLP Protobuf+Gzip (buffered in memory because flush_ms=60000)
python3 - "${SERVE_PORT}" <<'PYEOF'
import gzip, json, struct, sys, urllib.request

port = sys.argv[1]
url = f"http://127.0.0.1:{port}/v1/logs"

otlp_json = {
    "resourceLogs": [{
        "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "smoke-json-svc"}}]},
        "scopeLogs": [{
            "logRecords": [{
                "timeUnixNano": "1767170401000000000",
                "severityNumber": 17,
                "severityText": "ERROR",
                "body": {"stringValue": "otlp json error for dave@otlp.io"},
                "traceId": "0102030405060708090a0b0c0d0e0f10",
                "spanId": "1112131415161718",
            }]
        }]
    }]
}
req = urllib.request.Request(url, data=json.dumps(otlp_json).encode(), method="POST",
                             headers={"Content-Type": "application/json"})
with urllib.request.urlopen(req, timeout=15) as r:
    assert r.status == 200, r.status

def pb_varint(v):
    out = bytearray()
    while True:
        b = v & 0x7F; v >>= 7
        if v: out.append(b | 0x80)
        else: out.append(b); break
    return bytes(out)
def pb_len(f, d): return pb_varint((f << 3) | 2) + pb_varint(len(d)) + d
def pb_str(f, s): return pb_len(f, s.encode())
def pb_kv(k, v): return pb_str(1, k) + pb_len(2, pb_str(1, v))

lrs = bytearray()
for i in range(3):
    lr = (pb_varint((1 << 3) | 1) + struct.pack("<Q", 1767170402000000000 + i * 1000)
          + pb_varint((2 << 3) | 0) + pb_varint(17)
          + pb_str(3, "ERROR")
          + pb_len(5, pb_str(1, f"otlp proto record {i} user=eve{i}@proto.io"))
          + pb_len(9, bytes(range(1, 17))) + pb_len(10, bytes(range(17, 25))))
    lrs.extend(pb_len(2, lr))
sl = pb_len(1, pb_str(1, "smoke-scope")) + bytes(lrs)
res = pb_len(1, pb_kv("service.name", "smoke-proto-svc"))
payload = gzip.compress(pb_len(1, pb_len(1, res) + pb_len(2, sl)))

req2 = urllib.request.Request(url, data=payload, method="POST",
                              headers={"Content-Type": "application/x-protobuf", "Content-Encoding": "gzip"})
with urllib.request.urlopen(req2, timeout=15) as r:
    assert r.status == 200, r.status
PYEOF

METRICS="$(curl -fsS "http://127.0.0.1:${SERVE_PORT}/metrics")"
echo "${METRICS}" | grep -q "chvein_rows_in_total"
echo "${METRICS}" | grep -q "chvein_queue_depth 4"

# Graceful SIGTERM drain MUST flush all 4 buffered rows and exit 0
kill -TERM "${SERVE_PID}"
wait "${SERVE_PID}"
SERVE_RC=$?
SERVE_PID=""
if [ "${SERVE_RC}" != "0" ]; then
  echo "FAIL: serve exited ${SERVE_RC} on SIGTERM (expected 0)" >&2
  cat "${SERVE_LOG}" >&2
  exit 1
fi
grep -q "chvein_serve_stopped" "${SERVE_LOG}"

JSON_CNT="$(ch_sql "SELECT count() FROM ${SMOKE_DB}.${SERVE_TABLE} WHERE ServiceName = 'smoke-json-svc'")"
PROTO_CNT="$(ch_sql "SELECT count() FROM ${SMOKE_DB}.${SERVE_TABLE} WHERE ServiceName = 'smoke-proto-svc'")"
SERVE_PII="$(ch_sql "SELECT count() FROM ${SMOKE_DB}.${SERVE_TABLE} WHERE Body LIKE '%dave@otlp.io%' OR Body LIKE '%@proto.io%'")"

if [ "${JSON_CNT}" != "1" ] || [ "${PROTO_CNT}" != "3" ] || [ "${SERVE_PII}" != "0" ]; then
  echo "FAIL: serve expected json=1 proto=3 pii=0, got json=${JSON_CNT} proto=${PROTO_CNT} pii=${SERVE_PII}" >&2
  cat "${SERVE_LOG}" >&2
  exit 1
fi
echo "[PASS] 5. chvein serve: /healthz, /readyz, OTLP JSON (1) + Protobuf+Gzip (3), /metrics, SIGTERM drain (exit 0), PII redacted"
echo "ALL SMOKE TESTS PASSED!"
