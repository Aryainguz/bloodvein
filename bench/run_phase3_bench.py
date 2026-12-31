#!/usr/bin/env python3
"""Phase 3 Live ClickHouse 27.1 Benchmarks:
1. Multi-core worker scaling (1, 2, 4, 8 workers) on 1M NDJSON logs (dry-run + live ClickHouse).
2. Live OTLP/HTTP Protobuf + Gzip ingestion (100,000 and 1,000,000 logs into ClickStack otel_logs):
   chvein serve (sharded SO_REUSEPORT + pipelined flushers) vs OpenTelemetry Collector Contrib 0.167.0,
   driven by identical 8-thread HTTP/1.1 keep-alive senders, 3-run median, row-count verified.
"""
import os as _os
_BENCH_DIR = _os.path.dirname(_os.path.abspath(__file__))
_ROOT_DIR = _os.path.dirname(_BENCH_DIR)
_CH_URL = _os.environ.get("CLICKHOUSE_URL", "http://127.0.0.1:8123")
_BENCH_DB = _os.environ.get("CHVEIN_BENCH_DB", "chvein_bench")
_TOOLS_DIR = _os.environ.get("BENCH_TOOLS_DIR", "/tmp/bench-tools")

import concurrent.futures, csv, gzip, http.client, os, queue, signal, socket, statistics, struct, subprocess, time, urllib.request

CH = _CH_URL

def ch(sql):
    req = urllib.request.Request(f"{CH}/", data=sql.encode(), method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode().strip()

def run_measured(cmd):
    t0 = time.perf_counter()
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    _, status, ru = os.wait4(p.pid, 0)
    t1 = time.perf_counter()
    out = p.stdout.read().decode()
    err = p.stderr.read().decode()
    assert os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0, f"cmd failed: {err}"
    return (t1 - t0) * 1000.0, ru.ru_utime + ru.ru_stime, ru.ru_maxrss / 1024.0, out

# --- PART 1: MULTI-CORE WORKER SCALING (1, 2, 4, 8) ---
print("=== PART 1: MULTI-CORE WORKER SCALING (1M NDJSON, 208.23 MiB, 3-run median) ===", flush=True)
scaling_rows = []
for mode in ["dry-run", "live-ch"]:
    for w in [1, 2, 4, 8]:
        walls, cpus, rsss = [], [], []
        for _ in range(3):
            if mode == "live-ch":
                ch(f"TRUNCATE TABLE {_BENCH_DB}.otel_logs")
            cmd = [
                _os.path.join(_ROOT_DIR, "bin", "chchvein-native"), "ship", _os.path.join(_BENCH_DIR, "logs_1m.ndjson"),
                "--endpoint", CH, "--database", _BENCH_DB, "--table", "otel_logs", "--schema", "compact",
                "--format", "rowbinary", "--compression", "lz4",
                "--batch-rows", "100000", "--batch-bytes", "67108864",
                "--min-status", "400", "--min-latency", "500", "--min-severity", "error", "--match-any",
                "--workers", str(w),
            ]
            if mode == "dry-run":
                cmd.append("--dry-run")
            wall, cpu, rss, _ = run_measured(cmd)
            walls.append(wall); cpus.append(cpu); rsss.append(rss)
        if mode == "live-ch":
            cnt = int(ch(f"SELECT count() FROM {_BENCH_DB}.otel_logs"))
            assert cnt == 567405, f"expected 567405, got {cnt}"
        med_w = statistics.median(walls)
        rec = {
            "mode": mode, "workers": w,
            "median_ms": round(med_w, 1), "min_ms": round(min(walls), 1), "max_ms": round(max(walls), 1),
            "rows_per_sec": int(1_000_000 / (med_w / 1000.0)),
            "mib_per_sec": round(208.23 / (med_w / 1000.0), 1),
            "cpu_sec": round(statistics.median(cpus), 2),
            "peak_rss_mib": round(statistics.median(rsss), 1),
        }
        scaling_rows.append(rec)
        print(f"  {mode:7s} workers={w}: med={rec['median_ms']:6.1f}ms ({rec['min_ms']}/{rec['max_ms']}) | {rec['rows_per_sec']:>9,} rows/s | {rec['mib_per_sec']:5.1f} MiB/s | CPU={rec['cpu_sec']}s | RSS={rec['peak_rss_mib']} MiB", flush=True)

with open(_os.path.join(_BENCH_DIR, "results_worker_scaling.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(scaling_rows[0].keys()))
    w.writeheader()
    w.writerows(scaling_rows)

# --- PART 2: LIVE OTLP/HTTP PROTOBUF + GZIP BENCHMARK (100k AND 1M) ---
def pb_varint(v):
    out = bytearray()
    while True:
        b = v & 0x7F; v >>= 7
        if v: out.append(b | 0x80)
        else: out.append(b); break
    return bytes(out)
def pb_len(field, data): return pb_varint((field << 3) | 2) + pb_varint(len(data)) + data
def pb_str(field, s): return pb_len(field, s.encode())
def pb_kv(k, v): return pb_str(1, k) + pb_len(2, pb_str(1, v))

def build_otlp_batch(batch_idx, rows_per_batch=1000):
    svcs = ["checkout-svc", "api-gateway", "payments-api", "auth-svc"]
    sevs = [(9, "INFO"), (13, "WARN"), (17, "ERROR"), (17, "ERROR")]
    lrs = bytearray()
    base_ts = 1767150000000000000 + batch_idx * 10_000_000
    tid = bytes(range(1, 17))
    sid = bytes(range(17, 25))
    for j in range(rows_per_batch):
        sn, st = sevs[j & 3]
        lr = (pb_varint((1 << 3) | 1) + struct.pack("<Q", base_ts + j * 1000)
              + pb_varint((2 << 3) | 0) + pb_varint(sn)
              + pb_str(3, st)
              + pb_len(5, pb_str(1, f"request {batch_idx}-{j} handled for user{j}@example.com"))
              + pb_len(6, pb_kv("http.response.status_code", "502" if sn >= 17 else "200"))
              + pb_len(6, pb_kv("user_email", f"user{j}@example.com"))
              + pb_len(9, tid) + pb_len(10, sid))
        lrs.extend(pb_len(2, lr))
    sc = pb_str(1, "http-server") + pb_str(2, "1.0.0")
    sl = pb_len(1, sc) + bytes(lrs)
    res = pb_len(1, pb_kv("service.name", svcs[batch_idx & 3]))
    rl = pb_len(1, res) + pb_len(2, sl)
    return gzip.compress(pb_len(1, rl), compresslevel=1)

print("\nPre-generating 100 unique gzipped OTLP protobuf templates (1,000 logs/req)...", flush=True)
TEMPLATE_BATCHES = [build_otlp_batch(i, 1000) for i in range(100)]

def send_all_otlp_keepalive(port, payloads, concurrency=8):
    q = queue.Queue()
    for p in payloads:
        q.put(p)
    headers = {
        "Content-Type": "application/x-protobuf",
        "Content-Encoding": "gzip",
        "Connection": "keep-alive",
    }
    def worker():
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
        try:
            while True:
                try:
                    payload = q.get_nowait()
                except queue.Empty:
                    return
                for attempt in range(3):
                    try:
                        conn.request("POST", "/v1/logs", body=payload, headers=headers)
                        resp = conn.getresponse()
                        resp.read()
                        assert resp.status in (200, 202), f"HTTP {resp.status}"
                        break
                    except (http.client.HTTPException, OSError):
                        conn.close()
                        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
                        if attempt == 2:
                            raise
        finally:
            conn.close()
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as ex:
        futs = [ex.submit(worker) for _ in range(concurrency)]
        for f in futs:
            f.result()

def wait_ch_rows(table, expected, timeout_s=60.0):
    deadline = time.perf_counter() + timeout_s
    while time.perf_counter() < deadline:
        try:
            c = int(ch(f"SELECT count() FROM default.{table}"))
            if c >= expected:
                return c
        except Exception:
            pass
        time.sleep(0.01)
    return int(ch(f"SELECT count() FROM default.{table}"))

def bench_otlp_collector(name, table, port, start_cmd, bin_path, payloads, total_rows, health_url=None, stop_sig=signal.SIGTERM):
    walls, send_ms_list, cpus, rsss = [], [], [], []
    last_cnt = 0
    for run in range(3):
        ch(f"DROP TABLE IF EXISTS default.{table}")
        proc = subprocess.Popen(start_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            for _ in range(150):
                try:
                    if health_url:
                        with urllib.request.urlopen(health_url, timeout=0.5) as r:
                            if r.status == 200: break
                    else:
                        with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                            break
                except Exception:
                    time.sleep(0.05)
            else:
                raise RuntimeError(f"{name} did not listen on :{port}")

            t0 = time.perf_counter()
            send_all_otlp_keepalive(port, payloads, concurrency=8)
            t_sent = time.perf_counter()
            last_cnt = wait_ch_rows(table, total_rows, timeout_s=45.0)
            t1 = time.perf_counter()

            proc.send_signal(stop_sig)
            _, status, ru = os.wait4(proc.pid, 0)
            if last_cnt < total_rows:
                last_cnt = wait_ch_rows(table, total_rows, timeout_s=10.0)
                t1 = time.perf_counter()
            assert last_cnt == total_rows, f"{name}: expected {total_rows}, got {last_cnt}"
            walls.append((t1 - t0) * 1000.0)
            send_ms_list.append((t_sent - t0) * 1000.0)
            cpus.append(ru.ru_utime + ru.ru_stime)
            rsss.append(ru.ru_maxrss / 1024.0)
        finally:
            if proc.poll() is None:
                proc.kill()
                try: os.wait4(proc.pid, 0)
                except Exception: pass
    ch(f"DROP TABLE IF EXISTS default.{table}")
    med_w = statistics.median(walls)
    med_s = statistics.median(send_ms_list)
    rec = {
        "scale": f"{total_rows // 1000}k" if total_rows < 1_000_000 else f"{total_rows // 1_000_000}M",
        "collector": name,
        "collector": name,
        "rows": total_rows,
        "median_ms": round(med_w, 1), "min_ms": round(min(walls), 1), "max_ms": round(max(walls), 1),
        "send_ms": round(med_s, 1),
        "rows_per_sec": int(total_rows / (med_w / 1000.0)),
        "cpu_sec": round(statistics.median(cpus), 2),
        "peak_rss_mib": round(statistics.median(rsss), 1),
        "bin_mib": round(os.path.getsize(bin_path) / (1024 * 1024), 2),
        "ch_rows_verified": last_cnt,
    }
    print(f"  [{rec['scale']}] {name:44s}: med={rec['median_ms']:6.1f}ms (send={rec['send_ms']:5.1f}ms) | {rec['rows_per_sec']:>9,} rows/s | CPU={rec['cpu_sec']:5.2f}s | RSS={rec['peak_rss_mib']:5.1f} MiB | CH={last_cnt:,}", flush=True)
    return rec

otel_cfg = "/tmp/otel_otlp_bench.yaml"
with open(otel_cfg, "w") as f:
    f.write("""receivers:
  otlp:
    protocols:
      http:
        endpoint: 127.0.0.1:14320
processors:
  batch:
    send_batch_size: 50000
    timeout: 200ms
exporters:
  clickhouse:
    endpoint: tcp://127.0.0.1:19000?dial_timeout=10s&compress=lz4
    database: default
    logs_table_name: bench_otlp_otel
    create_schema: true
service:
  telemetry:
    logs:
      level: error
  pipelines:
    logs:
      receivers: [otlp]
      processors: [batch]
      exporters: [clickhouse]
""")

otlp_results = []
for scale_label, num_reqs in [("100k", 100), ("1M", 1000)]:
    payloads = [TEMPLATE_BATCHES[i % len(TEMPLATE_BATCHES)] for i in range(num_reqs)]
    total_rows = num_reqs * 1000
    wire_mib = sum(len(b) for b in payloads) / (1024 * 1024)
    print(f"\n=== PART 2 ({scale_label}): LIVE OTLP/HTTP PROTOBUF+GZIP ({total_rows:,} LOGS, {wire_mib:.2f} MiB wire, 8 keep-alive senders, 3-run median) ===", flush=True)

    otlp_results.append(bench_otlp_collector(
        "chvein serve (RowBinary+LZ4, PII redact)",
        "bench_otlp_vein", 14318,
        [
            _os.path.join(_ROOT_DIR, "bin", "chchvein-native"), "serve",
            "--listen", "127.0.0.1:14318",
            "--endpoint", CH, "--database", _BENCH_DB, "--table", "bench_otlp_chvein",
            "--schema", "clickstack", "--format", "rowbinary", "--compression", "lz4",
            "--batch-rows", "50000", "--batch-bytes", "33554432", "--flush-ms", "200", "--create-table",
        ],
        _os.path.join(_ROOT_DIR, "bin", "chchvein-native"),
        payloads, total_rows,
        health_url="http://127.0.0.1:14318/healthz",
    ))

    otlp_results.append(bench_otlp_collector(
        "chvein serve (RowBinary+LZ4, no-redact)",
        "bench_otlp_vein_nr", 14319,
        [
            _os.path.join(_ROOT_DIR, "bin", "chchvein-native"), "serve",
            "--listen", "127.0.0.1:14319",
            "--endpoint", CH, "--database", _BENCH_DB, "--table", "bench_otlp_chvein_nr",
            "--schema", "clickstack", "--format", "rowbinary", "--compression", "lz4",
            "--batch-rows", "50000", "--batch-bytes", "33554432", "--flush-ms", "200", "--create-table", "--no-redact",
        ],
        _os.path.join(_ROOT_DIR, "bin", "chchvein-native"),
        payloads, total_rows,
        health_url="http://127.0.0.1:14319/healthz",
    ))

    otlp_results.append(bench_otlp_collector(
        "OTelCol Contrib 0.167.0 (otlp->ch TCP+LZ4)",
        "bench_otlp_otel", 14320,
        [_os.path.join(_TOOLS_DIR, "otelcol-contrib"), "--config", otel_cfg],
        _os.path.join(_TOOLS_DIR, "otelcol-contrib"),
        payloads, total_rows,
    ))

with open(_os.path.join(_BENCH_DIR, "results_otlp_protobuf.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(otlp_results[0].keys()))
    w.writeheader()
    w.writerows(otlp_results)
print("\nSaved results_worker_scaling.csv and results_otlp_protobuf.csv")
