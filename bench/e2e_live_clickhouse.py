#!/usr/bin/env python3
"""True end-to-end integration test suite for chvein against a live ClickHouse server."""
import os, subprocess, tempfile, shutil, urllib.request, json

CH_URL = os.environ.get("CHVEIN_TEST_CH_URL", os.environ.get("CLICKHOUSE_URL", "http://127.0.0.1:18123"))
VEIN = os.environ.get("CHVEIN_BIN", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "bin", "chvein-native")))

def ch_post(sql):
    req = urllib.request.Request(CH_URL + "/", data=sql.encode(), method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode().strip()

def ch_count(where="1=1"):
    return int(ch_post(f"SELECT count() FROM default.otel_logs WHERE {where}"))

def ch_truncate():
    ch_post("TRUNCATE TABLE default.otel_logs")

def run(cmd, stdin_data=None, check=True):
    p = subprocess.run(cmd, input=stdin_data, capture_output=True, text=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"Command failed ({p.returncode}): {cmd}\nSTDOUT: {p.stdout}\nSTDERR: {p.stderr}")
    return p

tmp = tempfile.mkdtemp(prefix="chvein_e2e_")
try:
    # Ensure table exists
    ch_post("""CREATE TABLE IF NOT EXISTS default.otel_logs (
        Timestamp Int64, SeverityText LowCardinality(String), SeverityNumber UInt8,
        ServiceName LowCardinality(String), TraceId String, SpanId String,
        StatusCode Int64, LatencyMs Int64, Path String, Body String, LogAttributes String
    ) ENGINE = MergeTree() ORDER BY (ServiceName, SeverityNumber, Timestamp)""")

    # 1. File ship (JSONEachRow + Gzip) with filter + PII redaction verification
    ch_truncate()
    f1 = os.path.join(tmp, "sample.ndjson")
    lines = [
        json.dumps({"ts": 1001, "level": "info", "service": "api", "trace_id": "tr1", "status": 200, "latency_ms": 20, "user_email": "ok@corp.io", "path": "/ok", "msg": "healthy"}),
        json.dumps({"ts": 1002, "level": "error", "service": "pay", "trace_id": "tr2", "status": 503, "latency_ms": 120, "user_email": "alice@corp.io", "path": "/pay", "msg": "failed for bob@corp.io with Bearer eyJhbGciOiJIUzI1NiJ9 and sk-1234567890abcdef"}),
        json.dumps({"ts": 1003, "level": "info", "service": "search", "trace_id": "tr3", "status": 200, "latency_ms": 950, "user_email": "slow@corp.io", "path": "/search", "msg": "slow query"}),
        json.dumps({"ts": 1004, "level": "warn", "service": "auth", "trace_id": "tr4", "status": 429, "latency_ms": 15, "user_email": "rate@corp.io", "path": "/login", "msg": "rate limited"}),
    ]
    with open(f1, "w") as f:
        f.write("\n".join(lines) + "\n")

    run([VEIN, "ship", f1, "--endpoint", CH_URL, "--format", "json", "--compression", "gzip",
         "--min-status", "400", "--min-latency", "500", "--min-severity", "error", "--match-any"])
    assert ch_count() == 3, f"expected 3 rows, got {ch_count()}"
    assert ch_count("StatusCode < 400 AND LatencyMs < 500 AND SeverityNumber < 17") == 0, "filtered-out row leaked!"
    assert ch_count("Body LIKE '%bob@corp.io%' OR Body LIKE '%eyJhbGci%' OR Body LIKE '%sk-1234567890abcdef%'") == 0, "PII leaked in Body!"
    assert ch_count("LogAttributes LIKE '%@corp.io%'") == 0, "email leaked in LogAttributes!"
    assert ch_count("LogAttributes = '{\"user_email\":\"[REDACTED]\"}'") == 3
    print("[PASS] 1. ship file (JSONEachRow + Gzip): count, filter exclusion, and PII redaction verified in ClickHouse")

    # 2. File ship (RowBinary + LZ4) into live ClickHouse
    ch_truncate()
    run([VEIN, "ship", f1, "--endpoint", CH_URL, "--format", "rowbinary", "--compression", "lz4",
         "--min-status", "400", "--min-latency", "500", "--min-severity", "error", "--match-any"])
    assert ch_count() == 3
    assert ch_count("ServiceName = 'pay' AND StatusCode = 503 AND SeverityNumber = 17") == 1
    print("[PASS] 2. ship file (RowBinary + LZ4): native binary decode verified in ClickHouse")

    # 3. Stdin pipe (vein ship -)
    ch_truncate()
    run([VEIN, "ship", "-", "--endpoint", CH_URL, "--format", "json", "--compression", "gzip"],
        stdin_data="\n".join(lines) + "\n")
    assert ch_count() == 4
    print("[PASS] 3. ship stdin (-): all 4 streamed rows verified in ClickHouse")

    # 4. OTLP/HTTP JSON /v1/logs file into live ClickHouse
    ch_truncate()
    otlp_path = os.path.join(tmp, "otlp.json")
    otlp_doc = {
        "resourceLogs": [{
            "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "checkout-otlp"}}]},
            "scopeLogs": [{
                "logRecords": [
                    {"timeUnixNano": "1767150000000000000", "severityNumber": 17, "severityText": "ERROR",
                     "body": {"stringValue": "card declined for jane@corp.io"}, "traceId": "deadbeef", "spanId": "1234"}
                ]
            }]
        }]
    }
    with open(otlp_path, "w") as f:
        json.dump(otlp_doc, f)
    run([VEIN, "otlp", otlp_path, "--endpoint", CH_URL, "--format", "json", "--compression", "gzip"])
    assert ch_count("ServiceName = 'checkout-otlp' AND TraceId = 'deadbeef'") == 1
    assert ch_count("Body LIKE '%jane@corp.io%'") == 0
    print("[PASS] 4. otlp /v1/logs JSON: mapped & PII-redacted row verified in ClickHouse")

    # 5. Crash / restart mid-file + partial trailing line test against live ClickHouse
    ch_truncate()
    rot_file = os.path.join(tmp, "tail_restart.ndjson")
    ckpt = os.path.join(tmp, "offsets.json")
    row_line = json.dumps({"ts": 2000, "level": "error", "service": "restart-svc", "trace_id": "t", "status": 500, "latency_ms": 10, "user_email": "x@y.io", "path": "/r", "msg": "m"})
    with open(rot_file, "w") as f:
        for _ in range(100):
            f.write(row_line + "\n")
    run([VEIN, "ship", rot_file, "--endpoint", CH_URL, "--checkpoint", ckpt, "--batch-rows", "40"])
    assert ch_count() == 100
    # Restart with no new data -> 0 duplicates
    run([VEIN, "ship", rot_file, "--endpoint", CH_URL, "--checkpoint", ckpt, "--batch-rows", "40"])
    assert ch_count() == 100
    # Append 50 complete lines + 1 partial line (simulating writer mid-flush)
    with open(rot_file, "a") as f:
        for _ in range(50):
            f.write(row_line + "\n")
        f.write(row_line[:40])
    run([VEIN, "ship", rot_file, "--endpoint", CH_URL, "--checkpoint", ckpt, "--batch-rows", "40"])
    assert ch_count() == 150
    # Complete the partial line -> exactly 1 more row lands
    with open(rot_file, "a") as f:
        f.write(row_line[40:] + "\n")
    run([VEIN, "ship", rot_file, "--endpoint", CH_URL, "--checkpoint", ckpt, "--batch-rows", "40"])
    assert ch_count() == 151
    print("[PASS] 5. checkpoint restart + partial trailing line: 151/151 rows, 0 drops, 0 duplicates in ClickHouse")

    # 6. DLQ persistence on outage + chvein dlq-replay into live ClickHouse
    ch_truncate()
    dlq_dir = os.path.join(tmp, "dlq")
    os.makedirs(dlq_dir, exist_ok=True)
    run([VEIN, "ship", f1, "--endpoint", "http://127.0.0.1:19999", "--format", "json", "--compression", "gzip",
         "--dlq", os.path.join(dlq_dir, "out")])
    dlq_files = [x for x in os.listdir(dlq_dir) if x.endswith(".dlq")]
    assert len(dlq_files) == 1, f"expected 1 dlq file, got {dlq_files}"
    run([VEIN, "dlq-replay", dlq_dir, "--endpoint", CH_URL, "--format", "json", "--compression", "gzip"])
    assert ch_count() == 4, f"expected 4 replayed rows in ClickHouse, got {ch_count()}"
    assert len([x for x in os.listdir(dlq_dir) if x.endswith(".dlq")]) == 0, "DLQ file not cleaned up after replay!"
    print("[PASS] 6. DLQ spillover + chvein dlq-replay: 4/4 rows recovered into ClickHouse and DLQ cleaned")

    print("\nALL 6 LIVE CLICKHOUSE E2E INTEGRATION TESTS PASSED!")
finally:
    shutil.rmtree(tmp, ignore_errors=True)
