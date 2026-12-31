#!/usr/bin/env python3
"""Multi-size live ClickHouse 27.1 benchmark matrix (10k, 100k, 1M, 5M logs)."""
import os as _os
_BENCH_DIR = _os.path.dirname(_os.path.abspath(__file__))
_ROOT_DIR = _os.path.dirname(_BENCH_DIR)
_CH_URL = _os.environ.get("CLICKHOUSE_URL", "http://127.0.0.1:8123")
_BENCH_DB = _os.environ.get("CHVEIN_BENCH_DB", "chvein_bench")
_TOOLS_DIR = _os.environ.get("BENCH_TOOLS_DIR", "/tmp/bench-tools")

import os, subprocess, time, statistics, csv, urllib.request, re

CH_URL = _CH_URL
DATASETS = [
    ("10k",  _os.path.join(_BENCH_DIR, "logs_10k.ndjson"),  10_000,    3),
    ("100k", _os.path.join(_BENCH_DIR, "logs_100k.ndjson"), 100_000,   3),
    ("1M",   _os.path.join(_BENCH_DIR, "logs_1m.ndjson"),   1_000_000, 3),
    ("5M",   _os.path.join(_BENCH_DIR, "logs_5m.ndjson"),   5_000_000, 3),
]

def ch_post(sql):
    req = urllib.request.Request(CH_URL + "/", data=sql.encode(), method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode().strip()

def ch_count():
    return int(ch_post(f"SELECT count() FROM {_BENCH_DB}.otel_logs"))

def ch_truncate():
    ch_post(f"TRUNCATE TABLE {_BENCH_DB}.otel_logs")

def run_with_rusage(cmd):
    r_fd, w_fd = os.pipe()
    t0 = time.perf_counter()
    pid = os.fork()
    if pid == 0:
        os.close(r_fd); os.dup2(w_fd, 1); os.close(w_fd)
        os.execvp(cmd[0], cmd)
    os.close(w_fd)
    chunks = []
    while True:
        c = os.read(r_fd, 4096)
        if not c: break
        chunks.append(c)
    os.close(r_fd)
    _, status, ru = os.wait4(pid, 0)
    elapsed = time.perf_counter() - t0
    if not os.WIFEXITED(status) or os.WEXITSTATUS(status) != 0:
        raise RuntimeError(f"Failed {cmd}: status={status}")
    cpu_s = ru.ru_utime + ru.ru_stime
    return elapsed, ru.ru_maxrss / 1024.0, cpu_s, b"".join(chunks).decode().strip()

BATCH_ROWS = "50000"
BATCH_BYTES = "33554432"

def targets_for(path, size_label):
    t = [
        ("chvein-native (RowBinary+LZ4)",  [_os.path.join(_ROOT_DIR, "bin", "chchvein-native"), "ship", path, "--endpoint", CH_URL, "--database", _BENCH_DB, "--schema", "compact", "--format", "rowbinary", "--compression", "lz4",  "--batch-rows", BATCH_ROWS, "--batch-bytes", BATCH_BYTES, "--min-status", "400", "--min-latency", "500", "--min-severity", "error", "--match-any"], _os.path.join(_ROOT_DIR, "bin", "chchvein-native")),
        ("chvein-native (RowBinary+None)", [_os.path.join(_ROOT_DIR, "bin", "chchvein-native"), "ship", path, "--endpoint", CH_URL, "--database", _BENCH_DB, "--schema", "compact", "--format", "rowbinary", "--compression", "none", "--batch-rows", BATCH_ROWS, "--batch-bytes", BATCH_BYTES, "--min-status", "400", "--min-latency", "500", "--min-severity", "error", "--match-any"], _os.path.join(_ROOT_DIR, "bin", "chchvein-native")),
        ("chvein-native (JSON+Gzip6)",     [_os.path.join(_ROOT_DIR, "bin", "chchvein-native"), "ship", path, "--endpoint", CH_URL, "--database", _BENCH_DB, "--schema", "compact", "--format", "json",      "--compression", "gzip", "--batch-rows", BATCH_ROWS, "--batch-bytes", BATCH_BYTES, "--min-status", "400", "--min-latency", "500", "--min-severity", "error", "--match-any"], _os.path.join(_ROOT_DIR, "bin", "chchvein-native")),
        ("chvein-generic (JSON+Gzip6)",    [_os.path.join(_ROOT_DIR, "bin", "chchvein-generic"),"ship", path, "--endpoint", CH_URL, "--database", _BENCH_DB, "--schema", "compact", "--format", "json",      "--compression", "gzip", "--batch-rows", BATCH_ROWS, "--batch-bytes", BATCH_BYTES, "--min-status", "400", "--min-latency", "500", "--min-severity", "error", "--match-any"], _os.path.join(_ROOT_DIR, "bin", "chchvein-generic")),
        ("Go 1.27 (JSON+Gzip6)",         [_os.path.join(_ROOT_DIR, "bin", "go_shipper"),  path, CH_URL, BATCH_ROWS], _os.path.join(_ROOT_DIR, "bin", "go_shipper")),
        ("Rust 1.85 native (JSON+Gzip6)",[_os.path.join(_ROOT_DIR, "bin", "rust_shipper_native"), path, CH_URL, BATCH_ROWS], _os.path.join(_ROOT_DIR, "bin", "rust_shipper_native")),
    ]
    if size_label == "5M":
        # Keep 5M focused on the 4 core comparisons so total runtime stays crisp
        return [t[0], t[2], t[4], t[5]]
    return t

rows_out = []
for label, path, n_lines, reps in DATASETS:
    if not os.path.exists(path):
        subprocess.run(["node", _os.path.join(_BENCH_DIR, "gen_logs.mjs"), path, str(n_lines)], check=True)
    mib = os.path.getsize(path) / (1024 * 1024)
    print(f"\n=== DATASET {label} ({n_lines:,} lines, {mib:.2f} MiB) -> LIVE ClickHouse 27.1 ===")
    print(f"{'Implementation':<32} {'Med(ms)':>8} {'Min/Max':>15} {'MiB/s':>7} {'Rows/s':>10} {'CPU(s)':>7} {'RSS(MiB)':>9} {'p50/p99':>11} {'CH Rows':>10}")
    print("-" * 118)
    expected_rows = None
    for name, cmd, bin_path in targets_for(path, label):
        # 1 warmup (skip warmup on 5M to save time, still 3 timed runs)
        if label != "5M":
            ch_truncate()
            run_with_rusage(cmd)
        times, rsses, cpus = [], [], []
        last_out = ""
        last_cnt = 0
        for _ in range(reps):
            ch_truncate()
            el, rss, cpu_s, out = run_with_rusage(cmd)
            cnt = ch_count()
            if expected_rows is None:
                expected_rows = cnt
            else:
                assert cnt == expected_rows, f"{label} {name}: expected {expected_rows}, got {cnt}"
            times.append(el); rsses.append(rss); cpus.append(cpu_s)
            last_out = out; last_cnt = cnt
        med_s = statistics.median(times)
        p50_m = re.search(r"p50_us=(\d+)", last_out)
        p99_m = re.search(r"p99_us=(\d+)", last_out)
        p50_ms = round(int(p50_m.group(1))/1000.0, 1) if p50_m else None
        p99_ms = round(int(p99_m.group(1))/1000.0, 1) if p99_m else None
        rec = {
            "dataset": label,
            "input_lines": n_lines,
            "input_mib": round(mib, 2),
            "implementation": name,
            "median_ms": round(med_s * 1000, 1),
            "min_ms": round(min(times) * 1000, 1),
            "max_ms": round(max(times) * 1000, 1),
            "mib_per_s": round(mib / med_s, 1),
            "rows_per_s": int(n_lines / med_s),
            "cpu_s": round(statistics.median(cpus), 3),
            "peak_rss_mib": round(statistics.median(rsses), 1),
            "p50_ms": p50_ms if p50_ms is not None else "",
            "p99_ms": p99_ms if p99_ms is not None else "",
            "bin_mib": round(os.path.getsize(bin_path) / (1024 * 1024), 2),
            "ch_rows_verified": last_cnt,
        }
        rows_out.append(rec)
        lat_str = f"{p50_ms:.0f}/{p99_ms:.0f}ms" if p50_ms is not None else "n/a"
        print(f"{name:<32} {rec['median_ms']:>8.1f} {rec['min_ms']:>7.1f}/{rec['max_ms']:<7.1f} {rec['mib_per_s']:>7.1f} {rec['rows_per_s']:>10,} {rec['cpu_s']:>7.2f} {rec['peak_rss_mib']:>9.1f} {lat_str:>11} {last_cnt:>10,}")

csv_path = _os.path.join(_BENCH_DIR, "results_live_matrix.csv")
with open(csv_path, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows_out[0].keys()))
    w.writeheader()
    w.writerows(rows_out)
print(f"\nSaved {len(rows_out)} rows to {csv_path}")
