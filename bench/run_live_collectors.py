#!/usr/bin/env python3
"""Benchmark official Vector 0.64.0 and OTel Collector Contrib 0.167.0 into live ClickHouse 27.1."""
import os, subprocess, time, statistics, csv, shutil, urllib.request

CH_URL = "http://127.0.0.1:18123"

def ch_post(sql):
    req = urllib.request.Request(CH_URL + "/", data=sql.encode(), method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode().strip()

def ch_count(table="default.otel_logs"):
    return int(ch_post(f"SELECT count() FROM {table}"))

def ch_truncate(table="default.otel_logs"):
    ch_post(f"TRUNCATE TABLE {table}")

def proc_stats(pid):
    rss_mib = 0.0
    cpu_s = 0.0
    try:
        with open(f"/proc/{pid}/status") as f:
            for ln in f:
                if ln.startswith("VmHWM:"):
                    rss_mib = int(ln.split()[1]) / 1024.0
        with open(f"/proc/{pid}/stat") as f:
            parts = f.read().split(")")[-1].split()
            utime = int(parts[11]); stime = int(parts[12])
            clk = os.sysconf(os.sysconf_names["SC_CLK_TCK"])
            cpu_s = (utime + stime) / clk
    except Exception:
        pass
    return rss_mib, cpu_s

results = []

# 1. Benchmark Vector 0.64.0 on 100k and 1M into default.otel_logs (exact parity: filter + redact + Gzip + 50k batch)
for label, path, n_lines, expected in [
    ("100k", "/workspace/vein/bench/logs_100k.ndjson", 100_000, 56_995),
    ("1M",   "/workspace/vein/bench/logs_1m.ndjson",   1_000_000, 567_405),
]:
    mib = os.path.getsize(path) / (1024 * 1024)
    times, rsses, cpus = [], [], []
    last_cnt = 0
    for run_i in range(3):
        shutil.rmtree("/tmp/vec-data", ignore_errors=True)
        os.makedirs("/tmp/vec-data", exist_ok=True)
        cfg = f"""
data_dir = "/tmp/vec-data"

[sources.in_file]
type = "file"
include = ["{path}"]
read_from = "beginning"
ignore_checkpoints = true

[transforms.parse_filter]
type = "remap"
inputs = ["in_file"]
source = '''
r = parse_json!(.message)
status = to_int!(r.status)
lat = to_int!(r.latency_ms)
lvl = downcase!(to_string!(r.level))
sev_num = if lvl == "error" {{ 17 }} else if lvl == "warn" {{ 13 }} else {{ 9 }}
sev_txt = upcase!(lvl)
if !(status >= 400 || lat >= 500 || sev_num >= 17) {{
  abort
}}
. = {{
  "Timestamp": to_int!(r.ts),
  "SeverityText": sev_txt,
  "SeverityNumber": sev_num,
  "ServiceName": to_string!(r.service),
  "TraceId": to_string!(r.trace_id),
  "SpanId": "",
  "StatusCode": status,
  "LatencyMs": lat,
  "Path": to_string!(r.path),
  "Body": to_string!(r.msg),
  "LogAttributes": encode_json({{"user_email": "[REDACTED]"}}),
}}
'''

[sinks.ch]
type = "clickhouse"
inputs = ["parse_filter"]
endpoint = "{CH_URL}"
database = "default"
table = "otel_logs"
compression = "gzip"
batch.max_events = 50000
batch.timeout_secs = 1
"""
        with open("/tmp/vec-bench.toml", "w") as f:
            f.write(cfg)
        ch_truncate("default.otel_logs")
        t0 = time.perf_counter()
        p = subprocess.Popen(["/tmp/bench-tools/vector", "--config", "/tmp/vec-bench.toml", "--quiet"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        max_rss = 0.0
        last_cpu = 0.0
        while True:
            r, c = proc_stats(p.pid)
            max_rss = max(max_rss, r)
            last_cpu = max(last_cpu, c)
            cnt = ch_count("default.otel_logs")
            if cnt >= expected:
                el = time.perf_counter() - t0
                last_cnt = cnt
                break
            if p.poll() is not None or (time.perf_counter() - t0) > 60:
                el = time.perf_counter() - t0
                last_cnt = cnt
                break
            time.sleep(0.05)
        p.terminate()
        _, err = p.communicate(timeout=10)
        if last_cnt != expected:
            print(f"Vector {label} run {run_i} got {last_cnt}/{expected}, stderr: {err.decode()[:300]}")
        times.append(el); rsses.append(max_rss); cpus.append(last_cpu)
    med_s = statistics.median(times)
    rec = {
        "dataset": label, "input_lines": n_lines, "input_mib": round(mib, 2),
        "implementation": "Vector 0.64.0 (Rust, VRL+Gzip)",
        "median_ms": round(med_s * 1000, 1),
        "min_ms": round(min(times) * 1000, 1),
        "max_ms": round(max(times) * 1000, 1),
        "mib_per_s": round(mib / med_s, 1),
        "rows_per_s": int(n_lines / med_s),
        "cpu_s": round(statistics.median(cpus), 2),
        "peak_rss_mib": round(statistics.median(rsses), 1),
        "bin_mib": round(os.path.getsize("/tmp/bench-tools/vector") / (1024 * 1024), 1),
        "ch_rows_verified": last_cnt,
    }
    results.append(rec)
    print(f"Vector {label}: med={rec['median_ms']}ms ({rec['min_ms']}/{rec['max_ms']}) | {rec['rows_per_s']:,} rows/s | {rec['mib_per_s']} MiB/s | CPU={rec['cpu_s']}s | RSS={rec['peak_rss_mib']} MiB | CH={last_cnt:,}")

# 2. Benchmark official OpenTelemetry Collector Contrib 0.167.0 (Go) on 100k logs into ClickHouse
# Note: OTel Collector clickhouse exporter creates its own otel_logs_otel table automatically via clickhouse://127.0.0.1:19000
for label, path, n_lines in [
    ("100k", "/workspace/vein/bench/logs_100k.ndjson", 100_000),
    ("1M",   "/workspace/vein/bench/logs_1m.ndjson",   1_000_000),
]:
    mib = os.path.getsize(path) / (1024 * 1024)
    times, rsses, cpus = [], [], []
    last_cnt = 0
    for run_i in range(3):
        try:
            ch_post("DROP TABLE IF EXISTS default.otelcol_logs")
        except Exception:
            pass
        otel_cfg = f"""
receivers:
  filelog:
    include: ["{path}"]
    start_at: beginning
    operators:
      - type: json_parser

processors:
  batch:
    send_batch_size: 50000
    timeout: 1s

exporters:
  clickhouse:
    endpoint: tcp://127.0.0.1:19000?dial_timeout=10s&compress=lz4
    database: default
    logs_table_name: otelcol_logs
    create_schema: true
    timeout: 15s

service:
  telemetry:
    logs:
      level: error
  pipelines:
    logs:
      receivers: [filelog]
      processors: [batch]
      exporters: [clickhouse]
"""
        with open("/tmp/otel-bench.yaml", "w") as f:
            f.write(otel_cfg)
        t0 = time.perf_counter()
        p = subprocess.Popen(["/tmp/bench-tools/otelcol-contrib", "--config=/tmp/otel-bench.yaml"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        max_rss = 0.0
        last_cpu = 0.0
        while True:
            r, c = proc_stats(p.pid)
            max_rss = max(max_rss, r)
            last_cpu = max(last_cpu, c)
            try:
                cnt = ch_count("default.otelcol_logs")
            except Exception:
                cnt = 0
            if cnt >= n_lines:
                el = time.perf_counter() - t0
                last_cnt = cnt
                break
            if p.poll() is not None or (time.perf_counter() - t0) > 60:
                el = time.perf_counter() - t0
                last_cnt = cnt
                break
            time.sleep(0.1)
        p.terminate()
        _, err = p.communicate(timeout=10)
        if last_cnt < n_lines:
            print(f"OTelCol {label} run {run_i} got {last_cnt}/{n_lines}, stderr: {err.decode()[:400]}")
        times.append(el); rsses.append(max_rss); cpus.append(last_cpu)
    med_s = statistics.median(times)
    rec = {
        "dataset": label, "input_lines": n_lines, "input_mib": round(mib, 2),
        "implementation": "OTel Collector Contrib 0.167.0 (Go, TCP+LZ4)",
        "median_ms": round(med_s * 1000, 1),
        "min_ms": round(min(times) * 1000, 1),
        "max_ms": round(max(times) * 1000, 1),
        "mib_per_s": round(mib / med_s, 1),
        "rows_per_s": int(n_lines / med_s),
        "cpu_s": round(statistics.median(cpus), 2),
        "peak_rss_mib": round(statistics.median(rsses), 1),
        "bin_mib": round(os.path.getsize("/tmp/bench-tools/otelcol-contrib") / (1024 * 1024), 1),
        "ch_rows_verified": last_cnt,
    }
    results.append(rec)
    print(f"OTelCol {label}: med={rec['median_ms']}ms ({rec['min_ms']}/{rec['max_ms']}) | {rec['rows_per_s']:,} rows/s | {rec['mib_per_s']} MiB/s | CPU={rec['cpu_s']}s | RSS={rec['peak_rss_mib']} MiB | CH={last_cnt:,}")

with open("/workspace/vein/bench/results_live_collectors.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(results[0].keys()))
    w.writeheader()
    w.writerows(results)
