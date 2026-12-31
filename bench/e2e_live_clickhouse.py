#!/usr/bin/env python3
"""True end-to-end integration test suite for chvein against a live ClickHouse server.

Uses a dedicated database (chvein_e2e) and cleans it up on exit so it never touches default.otel_logs.
"""
import gzip
import json
import os
import signal
import shutil
import struct
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

CH_URL = os.environ.get("CHVEIN_TEST_CH_URL", os.environ.get("CLICKHOUSE_URL", "http://127.0.0.1:8123"))
CHVEIN = os.environ.get("CHVEIN_BIN", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "bin", "chvein-native")))
E2E_DB = os.environ.get("CHVEIN_E2E_DB", "chvein_e2e")
SERVE_PORT = int(os.environ.get("CHVEIN_E2E_PORT", "14338"))


def ch_post(sql):
    req = urllib.request.Request(CH_URL + "/", data=sql.encode(), method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode().strip()


def ch_count(table="otel_logs", where="1=1"):
    return int(ch_post(f"SELECT count() FROM {E2E_DB}.{table} WHERE {where}"))


def run(cmd, stdin_data=None, check=True):
    p = subprocess.run(cmd, input=stdin_data, capture_output=True, text=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"Command failed ({p.returncode}): {cmd}\nSTDOUT: {p.stdout}\nSTDERR: {p.stderr}")
    return p


tmp = tempfile.mkdtemp(prefix="chvein_e2e_")
try:
    ch_post(f"CREATE DATABASE IF NOT EXISTS {E2E_DB}")

    # 1. Unified default schema: init + ship (ClickStack default, no --schema needed)
    ch_post(f"DROP TABLE IF EXISTS {E2E_DB}.otel_logs")
    run([CHVEIN, "init", "--endpoint", CH_URL, "--database", E2E_DB, "--table", "otel_logs"])

    f1 = os.path.join(tmp, "sample.ndjson")
    lines = [
        json.dumps({"ts": 1767170400001, "level": "info", "service": "api", "trace_id": "tr1", "status": 200, "latency_ms": 20, "user_email": "ok@corp.io", "path": "/ok", "msg": "healthy"}),
        json.dumps({"ts": 1767170400002, "level": "error", "service": "pay", "trace_id": "tr2", "status": 503, "latency_ms": 120, "user_email": "alice@corp.io", "path": "/pay", "msg": "failed for bob@corp.io with Bearer eyJhbGciOiJIUzI1NiJ9 and sk-1234567890abcdef api_key=sk_live_999999"}),
        json.dumps({"ts": 1767170400003, "level": "info", "service": "search", "trace_id": "tr3", "status": 200, "latency_ms": 950, "user_email": "slow@corp.io", "path": "/search", "msg": "slow query"}),
        json.dumps({"ts": 1767170400004, "level": "warn", "service": "auth", "trace_id": "tr4", "status": 429, "latency_ms": 15, "user_email": "rate@corp.io", "path": "/login", "msg": "rate limited"}),
    ]
    with open(f1, "w") as f:
        f.write("\n".join(lines) + "\n")

    run([CHVEIN, "ship", f1, "--endpoint", CH_URL, "--database", E2E_DB, "--table", "otel_logs",
         "--format", "json", "--compression", "gzip",
         "--min-status", "400", "--min-latency", "500", "--min-severity", "error", "--match-any"])
    assert ch_count() == 3, f"expected 3 rows, got {ch_count()}"
    assert ch_count(where="Body LIKE '%bob@corp.io%' OR Body LIKE '%eyJhbGci%' OR Body LIKE '%sk-1234567890abcdef%' OR Body LIKE '%sk_live_999999%'") == 0, "PII leaked in Body!"
    assert ch_count(where="ScopeName = 'chvein'") == 3, "ScopeName should be chvein"
    print("[PASS] 1. init + ship default ClickStack schema (JSON+Gzip): count, filter, PII & api_key= redaction, ScopeName=chvein")

    # 2. RowBinary + LZ4 on ClickStack schema + explicit --schema compact on compact table
    ch_post(f"TRUNCATE TABLE {E2E_DB}.otel_logs")
    run([CHVEIN, "ship", f1, "--endpoint", CH_URL, "--database", E2E_DB, "--table", "otel_logs",
         "--format", "rowbinary", "--compression", "lz4",
         "--min-status", "400", "--min-latency", "500", "--min-severity", "error", "--match-any"])
    assert ch_count() == 3
    assert ch_count(where="ServiceName = 'pay' AND SeverityNumber = 17") == 1

    ch_post(f"DROP TABLE IF EXISTS {E2E_DB}.compact_logs")
    run([CHVEIN, "init", "--endpoint", CH_URL, "--database", E2E_DB, "--table", "compact_logs", "--schema=compact"])
    run([CHVEIN, "ship", f1, "--endpoint", CH_URL, "--database", E2E_DB, "--table", "compact_logs",
         "--schema=compact", "--format=rowbinary", "--compression=lz4"])
    assert ch_count("compact_logs") == 4
    print("[PASS] 2. RowBinary+LZ4 ClickStack & explicit --schema=compact honored consistently")

    # 3. Stdin pipe + final line without trailing newline (serial & parallel with checkpoint)
    ch_post(f"TRUNCATE TABLE {E2E_DB}.otel_logs")
    run([CHVEIN, "ship", "-", "--endpoint", CH_URL, "--database", E2E_DB, "--table", "otel_logs",
         "--format", "json", "--compression", "gzip"], stdin_data="\n".join(lines))
    assert ch_count() == 4

    no_nl = os.path.join(tmp, "no_newline.ndjson")
    with open(no_nl, "w") as f:
        f.write("\n".join(lines))  # intentionally NO trailing newline
    ch_post(f"TRUNCATE TABLE {E2E_DB}.otel_logs")
    ck_serial = os.path.join(tmp, "ck_serial.json")
    run([CHVEIN, "ship", no_nl, "--endpoint", CH_URL, "--database", E2E_DB, "--table", "otel_logs", "--checkpoint", ck_serial])
    assert ch_count() == 4, f"serial no-newline expected 4, got {ch_count()}"

    ch_post(f"TRUNCATE TABLE {E2E_DB}.otel_logs")
    ck_par = os.path.join(tmp, "ck_par.json")
    run([CHVEIN, "ship", no_nl, "--endpoint", CH_URL, "--database", E2E_DB, "--table", "otel_logs", "--workers", "2", "--checkpoint", ck_par])
    assert ch_count() == 4, f"parallel no-newline with checkpoint expected 4, got {ch_count()}"
    print("[PASS] 3. stdin pipe and final-line-without-newline (serial & parallel+checkpoint)")

    # 4. Failed batch with NO DLQ: exits nonzero AND does NOT advance checkpoint
    ch_post(f"TRUNCATE TABLE {E2E_DB}.otel_logs")
    ck_fail = os.path.join(tmp, "ck_fail.json")
    bad = run([CHVEIN, "ship", f1, "--endpoint", "http://127.0.0.1:1", "--database", E2E_DB, "--table", "otel_logs",
               "--checkpoint", ck_fail], check=False)
    assert bad.returncode != 0, f"expected nonzero exit on failed batch without DLQ, got {bad.returncode}"
    # Rerun with live ClickHouse -> must ship all 4 rows (checkpoint did not advance!)
    run([CHVEIN, "ship", f1, "--endpoint", CH_URL, "--database", E2E_DB, "--table", "otel_logs",
         "--checkpoint", ck_fail])
    assert ch_count() == 4, f"expected 4 rows after recovery from failed batch, got {ch_count()}"
    # Second rerun with live ClickHouse -> 0 new rows (checkpoint advanced after success)
    run([CHVEIN, "ship", f1, "--endpoint", CH_URL, "--database", E2E_DB, "--table", "otel_logs",
         "--checkpoint", ck_fail])
    assert ch_count() == 4
    print("[PASS] 4. failed batch without DLQ exits nonzero and never advances checkpoint")

    # 5. Directory DLQ (non-colliding across runs) + dlq-replay + missing dir fails nonzero
    ch_post(f"TRUNCATE TABLE {E2E_DB}.otel_logs")
    dlq_dir = os.path.join(tmp, "dlq_dir")
    run([CHVEIN, "ship", f1, "--endpoint", "http://127.0.0.1:1", "--database", E2E_DB, "--table", "otel_logs",
         "--format", "json", "--compression", "none", "--dlq", dlq_dir])
    run([CHVEIN, "ship", f1, "--endpoint", "http://127.0.0.1:1", "--database", E2E_DB, "--table", "otel_logs",
         "--format", "json", "--compression", "none", "--dlq", dlq_dir])
    dlq_files = [x for x in os.listdir(dlq_dir) if x.endswith(".dlq")]
    assert len(dlq_files) == 2, f"expected 2 non-colliding DLQ files in dir, got {dlq_files}"

    missing_replay = run([CHVEIN, "dlq-replay", os.path.join(tmp, "does_not_exist"),
                          "--endpoint", CH_URL, "--database", E2E_DB, "--table", "otel_logs"], check=False)
    assert missing_replay.returncode != 0, "dlq-replay on missing dir must exit nonzero"

    run([CHVEIN, "dlq-replay", dlq_dir, "--endpoint", CH_URL, "--database", E2E_DB, "--table", "otel_logs",
         "--format", "json", "--compression", "none"])
    assert ch_count() == 8, f"expected 8 replayed rows from 2 DLQ files, got {ch_count()}"
    assert len([x for x in os.listdir(dlq_dir) if x.endswith(".dlq")]) == 0
    print("[PASS] 5. directory DLQ writes unique files across runs; dlq-replay recovers all & fails on missing dir")

    # 6. check-config validates TOML & exits 2 on invalid/missing file; unknown CLI flags exit 2
    bad_toml = os.path.join(tmp, "bad.toml")
    with open(bad_toml, "w") as f:
        f.write('[batch]\nformat = "rowbin"\n')
    r_bad_toml = run([CHVEIN, "check-config", "--config", bad_toml], check=False)
    assert r_bad_toml.returncode == 2, f"expected exit 2 on bad TOML, got {r_bad_toml.returncode}"
    r_missing = run([CHVEIN, "check-config", "--config", os.path.join(tmp, "no_such.toml")], check=False)
    assert r_missing.returncode == 2, f"expected exit 2 on missing TOML, got {r_missing.returncode}"
    r_unk = run([CHVEIN, "ship", "--frobnicate"], check=False)
    assert r_unk.returncode == 2, f"expected exit 2 on unknown flag, got {r_unk.returncode}"
    print("[PASS] 6. check-config rejects invalid/missing TOML (exit 2); unknown CLI flags rejected (exit 2)")

    # 7. serve SIGTERM graceful drain: buffered 200-acked OTLP rows MUST land in ClickHouse + 415 on bad encoding
    ch_post(f"TRUNCATE TABLE {E2E_DB}.otel_logs")
    serve_log = os.path.join(tmp, "serve.log")
    with open(serve_log, "w") as lf:
        proc = subprocess.Popen(
            [CHVEIN, "serve",
             f"--listen=127.0.0.1:{SERVE_PORT}",
             f"--endpoint={CH_URL}",
             f"--database={E2E_DB}",
             "--table=otel_logs",
             "--batch-rows=50000",
             "--flush-ms=60000"],
            stdout=lf, stderr=lf,
        )
    try:
        for _ in range(60):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{SERVE_PORT}/healthz", timeout=1) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(0.1)

        # 7a. Unsupported Content-Encoding must return 415
        req_415 = urllib.request.Request(
            f"http://127.0.0.1:{SERVE_PORT}/v1/logs",
            data=b"{}",
            method="POST",
            headers={"Content-Type": "application/json", "Content-Encoding": "br"},
        )
        try:
            urllib.request.urlopen(req_415, timeout=5)
            raise AssertionError("expected 415 for Content-Encoding: br")
        except urllib.error.HTTPError as e:
            assert e.code == 415, f"expected 415, got {e.code}"

        # 7b. POST 5 OTLP JSON records with flush_ms=60000 (buffered in memory, 200-acked)
        for i in range(5):
            payload = {
                "resourceLogs": [{
                    "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "sigterm-svc"}}]},
                    "scopeLogs": [{
                        "logRecords": [{
                            "timeUnixNano": str(1767170500000000000 + i),
                            "severityNumber": 17,
                            "severityText": "ERROR",
                            "body": {"stringValue": f"buffered row {i}"},
                        }]
                    }]
                }]
            }
            req = urllib.request.Request(
                f"http://127.0.0.1:{SERVE_PORT}/v1/logs",
                data=json.dumps(payload).encode(),
                method="POST",
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=5) as r:
                assert r.status == 200

        # Send SIGTERM immediately while rows are still buffered (flush_ms=60000)
        proc.send_signal(signal.SIGTERM)
        rc = proc.wait(timeout=15)
        assert rc == 0, f"serve SIGTERM exited {rc}, expected 0"
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()

    with open(serve_log) as lf:
        log_text = lf.read()
    assert "chvein_serve_stopped" in log_text, f"missing chvein_serve_stopped in log: {log_text}"
    got = ch_count(where="ServiceName = 'sigterm-svc'")
    assert got == 5, f"SIGTERM drain lost buffered rows: expected 5 in ClickHouse, got {got}"
    print("[PASS] 7. serve SIGTERM drains 5/5 buffered 200-acked OTLP rows to ClickHouse with exit 0; 415 on unsupported Content-Encoding")

    print("\nALL 7 LIVE E2E TESTS PASSED!")
finally:
    try:
        ch_post(f"DROP DATABASE IF EXISTS {E2E_DB}")
    except Exception:
        pass
    shutil.rmtree(tmp, ignore_errors=True)
