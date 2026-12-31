#!/usr/bin/env python3
"""Phase 3 Live ClickHouse 27.1 Benchmarks:
1. Multi-core worker scaling (1, 2, 4, 8 workers) on 1M NDJSON logs (dry-run + live ClickHouse).
2. Live OTLP/HTTP Protobuf + Gzip ingestion (100,000 logs into ClickStack otel_logs):
   vein serve vs OpenTelemetry Collector Contrib 0.167.0 vs Vector 0.64.0 (ClickStack swap demo).
"""
import concurrent.futures, csv, gzip, os, signal, statistics, struct, subprocess, time, urllib.request

CH = "http://127.0.0.1:18123"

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
print("=== PART 1: MULTI-CORE WORKER SCALING (1M NDJSON, 208.23 MiB, 3-run median) ===")
scaling_rows = []
for mode in ["dry-run", "live-ch"]:
    for w in [1, 2, 4, 8]:
        walls, cpus, rsss = [], [], []
        for _ in range(3):
            if mode == "live-ch":
                ch("TRUNCATE TABLE default.otel_logs")
            cmd = [
                "/workspace/vein/bin/vein-native", "ship", "/workspace/vein/bench/logs_1m.ndjson",
                "--endpoint", CH, "--table", "otel_logs",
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
            cnt = int(ch("SELECT count() FROM default.otel_logs"))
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
        print(f"  {mode:7s} workers={w}: med={rec['median_ms']:6.1f}ms ({rec['min_ms']}/{rec['max_ms']}) | {rec['rows_per_sec']:>9,} rows/s | {rec['mib_per_sec']:5.1f} MiB/s | CPU={rec['cpu_sec']}s | RSS={rec['peak_rss_mib']} MiB")

with open("/workspace/vein/bench/results_worker_scaling.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(scaling_rows[0].keys()))
    w.writeheader()
    w.writerows(scaling_rows)

# --- PART 2: LIVE OTLP/HTTP PROTOBUF + GZIP BENCHMARK (CLICKSTACK SWAP DEMO) ---
print("\n=== PART 2: LIVE OTLP/HTTP PROTOBUF+GZIP INGESTION (100,000 LOGS -> CLICKSTACK otel_logs, 3-run median) ===")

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

NUM_BATCHES = 100
ROWS_PER_BATCH = 1000
TOTAL_OTLP_ROWS = NUM_BATCHES * ROWS_PER_BATCH
print(f"Pre-generating {NUM_BATCHES} gzipped OTLP protobuf batches ({TOTAL_OTLP_ROWS:,} logs)...")
otlp_batches = [build_otlp_batch(i, ROWS_PER_BATCH) for i in range(NUM_BATCHES)]
total_wire_mib = sum(len(b) for b in otlp_batches) / (1024 * 1024)
print(f"Compressed OTLP protobuf wire size: {total_wire_mib:.2f} MiB")

def send_all_otlp(url, batches, concurrency=4):
    def post_one(payload):
        req = urllib.request.Request(
            url, data=payload, method="POST",
            headers={"Content-Type": "application/x-protobuf", "Content-Encoding": "gzip"},
        )
        with urllib.request.urlopen(req, timeout=30) as r:
            assert r.status in (200, 202), r.status
            r.read()
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as ex:
        list(ex.map(post_one, batches))

def wait_ch_rows(table, expected, timeout_s=30.0):
    deadline = time.perf_counter() + timeout_s
    while time.perf_counter() < deadline:
        try:
            c = int(ch(f"SELECT count() FROM default.{table}"))
            if c >= expected:
                return c
        except Exception:
            pass
        time.sleep(0.05)
    return int(ch(f"SELECT count() FROM default.{table}"))

def bench_otlp_collector(name, table, port, start_cmd, bin_path, health_url=None, stop_sig=signal.SIGTERM):
    walls, cpus, rsss = [], [], []
    last_cnt = 0
    for run in range(3):
        ch(f"DROP TABLE IF EXISTS default.{table}")
        proc = subprocess.Popen(start_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            # Wait for port ready
            for _ in range(100):
                try:
                    if health_url:
                        with urllib.request.urlopen(health_url, timeout=0.5) as r:
                            if r.status == 200: break
                    else:
                        import socket
                        with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                            break
                except Exception:
                    time.sleep(0.05)
            else:
                raise RuntimeError(f"{name} did not listen on :{port}")

            t0 = time.perf_counter()
            send_all_otlp(f"http://127.0.0.1:{port}/v1/logs", otlp_batches, concurrency=4)
            # Wait for ClickHouse to have all rows (or flush on SIGTERM)
            last_cnt = wait_ch_rows(table, TOTAL_OTLP_ROWS, timeout_s=20.0)
            t1 = time.perf_counter()

            proc.send_signal(stop_sig)
            _, status, ru = os.wait4(proc.pid, 0)
            if last_cnt < TOTAL_OTLP_ROWS:
                last_cnt = wait_ch_rows(table, TOTAL_OTLP_ROWS, timeout_s=5.0)
                t1 = time.perf_counter()
            assert last_cnt == TOTAL_OTLP_ROWS, f"{name}: expected {TOTAL_OTLP_ROWS}, got {last_cnt}"
            walls.append((t1 - t0) * 1000.0)
            cpus.append(ru.ru_utime + ru.ru_stime)
            rsss.append(ru.ru_maxrss / 1024.0)
        finally:
            if proc.poll() is None:
                proc.kill()
                try: os.wait4(proc.pid, 0)
                except Exception: pass
    ch(f"DROP TABLE IF EXISTS default.{table}")
    med_w = statistics.median(walls)
    rec = {
        "collector": name,
        "rows": TOTAL_OTLP_ROWS,
        "median_ms": round(med_w, 1), "min_ms": round(min(walls), 1), "max_ms": round(max(walls), 1),
        "rows_per_sec": int(TOTAL_OTLP_ROWS / (med_w / 1000.0)),
        "cpu_sec": round(statistics.median(cpus), 2),
        "peak_rss_mib": round(statistics.median(rsss), 1),
        "bin_mib": round(os.path.getsize(bin_path) / (1024 * 1024), 2),
        "ch_rows_verified": last_cnt,
    }
    print(f"  {name:44s}: med={rec['median_ms']:6.1f}ms ({rec['min_ms']}/{rec['max_ms']}) | {rec['rows_per_sec']:>8,} rows/s | CPU={rec['cpu_sec']}s | RSS={rec['peak_rss_mib']} MiB | Bin={rec['bin_mib']} MiB | CH={last_cnt:,}")
    return rec

otlp_results = []

# 1. vein serve (ClickStack 16-col RowBinary+LZ4 + PII redaction)
otlp_results.append(bench_otlp_collector(
    "vein serve (RowBinary+LZ4, PII redact)",
    "bench_otlp_vein", 14318,
    [
        "/workspace/vein/bin/vein-native", "serve",
        "--listen", "127.0.0.1:14318",
        "--endpoint", CH, "--table", "bench_otlp_vein",
        "--schema", "clickstack", "--format", "rowbinary", "--compression", "lz4",
        "--batch-rows", "50000", "--batch-bytes", "33554432", "--flush-ms", "200", "--create-table",
    ],
    "/workspace/vein/bin/vein-native",
    health_url="http://127.0.0.1:14318/healthz",
))

# 2. vein serve (--no-redact, parity with OTelCol no-redact)
otlp_results.append(bench_otlp_collector(
    "vein serve (RowBinary+LZ4, no-redact)",
    "bench_otlp_vein_nr", 14319,
    [
        "/workspace/vein/bin/vein-native", "serve",
        "--listen", "127.0.0.1:14319",
        "--endpoint", CH, "--table", "bench_otlp_vein_nr",
        "--schema", "clickstack", "--format", "rowbinary", "--compression", "lz4",
        "--batch-rows", "50000", "--batch-bytes", "33554432", "--flush-ms", "200", "--create-table", "--no-redact",
    ],
    "/workspace/vein/bin/vein-native",
    health_url="http://127.0.0.1:14319/healthz",
))

# 3. Official OpenTelemetry Collector Contrib 0.167.0 (otlp HTTP -> batch -> clickhouse TCP+LZ4)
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
otlp_results.append(bench_otlp_collector(
    "OTelCol Contrib 0.167.0 (otlp->ch TCP+LZ4)",
    "bench_otlp_otel", 14320,
    ["/tmp/bench-tools/otelcol-contrib", "--config", otel_cfg],
    "/tmp/bench-tools/otelcol-contrib",
))

with open("/workspace/vein/bench/results_otlp_protobuf.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(otlp_results[0].keys()))
    w.writeheader()
    w.writerows(otlp_results)
print("Saved results_worker_scaling.csv and results_otlp_protobuf.csv")
