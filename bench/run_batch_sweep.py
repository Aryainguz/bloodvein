#!/usr/bin/env python3
import os as _os
_BENCH_DIR = _os.path.dirname(_os.path.abspath(__file__))
_ROOT_DIR = _os.path.dirname(_BENCH_DIR)
_CH_URL = _os.environ.get("CLICKHOUSE_URL", "http://127.0.0.1:8123")
_BENCH_DB = _os.environ.get("CHVEIN_BENCH_DB", "chvein_bench")
_TOOLS_DIR = _os.environ.get("BENCH_TOOLS_DIR", "/tmp/bench-tools")

import csv, os, re, statistics, subprocess, time, urllib.request

CH = _CH_URL
def ch_exec(q):
    req = urllib.request.Request(f"{CH}/", data=q.encode(), method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode().strip()

LAT_RE = re.compile(r"p50_us=([0-9]+) p99_us=([0-9]+) p999_us=([0-9]+)")

def run_measured(cmd):
    t0 = time.perf_counter()
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    _, status, ru = os.wait4(p.pid, 0)
    t1 = time.perf_counter()
    out = p.stdout.read().decode()
    err = p.stderr.read().decode()
    assert os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0, err
    return (t1 - t0) * 1000.0, ru.ru_utime + ru.ru_stime, ru.ru_maxrss / 1024.0, out

rows = []
for batch in [10_000, 50_000, 100_000]:
    for fmt, comp in [("rowbinary", "lz4"), ("json", "gzip")]:
        walls, cpus, rsss, p50s, p99s = [], [], [], [], []
        for _ in range(3):
            ch_exec(f"TRUNCATE TABLE {_BENCH_DB}.otel_logs")
            w, c, r, out = run_measured([
                _os.path.join(_ROOT_DIR, "bin", "chchvein-native"), "ship", _os.path.join(_BENCH_DIR, "logs_1m.ndjson"),
                "--endpoint", CH, "--database", _BENCH_DB, "--table", "otel_logs", "--schema", "compact",
                "--batch-rows", str(batch), "--batch-bytes", "67108864",
                "--format", fmt, "--compression", comp,
                "--min-status", "400", "--min-latency", "500", "--min-severity", "error", "--match-any",
            ])
            walls.append(w); cpus.append(c); rsss.append(r)
            lm = LAT_RE.search(out)
            if lm:
                p50s.append(int(lm.group(1))/1000.0)
                p99s.append(int(lm.group(2))/1000.0)
        cnt = int(ch_exec(f"SELECT count() FROM {_BENCH_DB}.otel_logs"))
        assert cnt == 567405, cnt
        med_w = statistics.median(walls)
        rec = {
            "batch_rows": batch, "format": fmt, "compression": comp,
            "median_ms": round(med_w, 1), "min_ms": round(min(walls), 1), "max_ms": round(max(walls), 1),
            "rows_per_sec": int(1_000_000 / (med_w / 1000.0)),
            "mib_per_sec": round(208.23 / (med_w / 1000.0), 1),
            "cpu_sec": round(statistics.median(cpus), 2),
            "peak_rss_mib": round(statistics.median(rsss), 1),
            "p50_ms": round(statistics.median(p50s), 1) if p50s else 0.0,
            "p99_ms": round(statistics.median(p99s), 1) if p99s else 0.0,
        }
        rows.append(rec)
        print(f"batch={batch:6d} {fmt:9s}+{comp:4s}: med={rec['median_ms']}ms ({rec['min_ms']}/{rec['max_ms']}) | {rec['rows_per_sec']:,} rows/s | CPU={rec['cpu_sec']}s | RSS={rec['peak_rss_mib']} MiB | p50={rec['p50_ms']}ms p99={rec['p99_ms']}ms")

with open(_os.path.join(_BENCH_DIR, "results_batch_sweep.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
