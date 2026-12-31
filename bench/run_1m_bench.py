import os, subprocess, time, statistics, json, urllib.request

DATA = "/workspace/vein/bench/logs_1m.ndjson"
DATA_MIB = os.path.getsize(DATA) / (1024 * 1024)
LINES = 1_000_000
ENDPOINT = "http://127.0.0.1:18123"

# Start local ClickHouse HTTP receiver
srv = subprocess.Popen(["/workspace/vein/bin/ch_receiver", "127.0.0.1:18123"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(0.3)

def reset_srv():
    urllib.request.urlopen(ENDPOINT + "/reset").read()

def get_srv_stats():
    with urllib.request.urlopen(ENDPOINT + "/stats") as r:
        return json.loads(r.read().decode())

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
        raise RuntimeError(f"Command failed: {cmd} status={status}")
    cpu_s = ru.ru_utime + ru.ru_stime
    cpu_pct = (cpu_s / elapsed) * 100.0 if elapsed > 0 else 0.0
    return elapsed, ru.ru_maxrss / 1024.0, cpu_pct, b"".join(chunks).decode().strip()

TARGETS = [
    ("vein (Blood native, RowBinary+LZ4)", ["/workspace/vein/bin/vein-native", "ship", DATA, "--endpoint", ENDPOINT, "--format", "rowbinary", "--compression", "lz4", "--batch-rows", "10000", "--min-status", "400", "--min-latency", "500", "--min-severity", "error", "--match-any"], "/workspace/vein/bin/vein-native"),
    ("vein (Blood native, JSON+LZ4)", ["/workspace/vein/bin/vein-native", "ship", DATA, "--endpoint", ENDPOINT, "--format", "json", "--compression", "lz4", "--batch-rows", "10000", "--min-status", "400", "--min-latency", "500", "--min-severity", "error", "--match-any"], "/workspace/vein/bin/vein-native"),
    ("vein (Blood native, JSON+Gzip6)", ["/workspace/vein/bin/vein-native", "ship", DATA, "--endpoint", ENDPOINT, "--format", "json", "--compression", "gzip", "--batch-rows", "10000", "--min-status", "400", "--min-latency", "500", "--min-severity", "error", "--match-any"], "/workspace/vein/bin/vein-native"),
    ("vein (Blood generic, JSON+Gzip6)", ["/workspace/vein/bin/vein-generic", "ship", DATA, "--endpoint", ENDPOINT, "--format", "json", "--compression", "gzip", "--batch-rows", "10000", "--min-status", "400", "--min-latency", "500", "--min-severity", "error", "--match-any"], "/workspace/vein/bin/vein-generic"),
    ("Go 1.27.3 (JSON+Gzip6, net/http)", ["/workspace/vein/bin/go_shipper", DATA, ENDPOINT], "/workspace/vein/bin/go_shipper"),
    ("Rust 1.85.1 (native, JSON+Gzip6)", ["/workspace/vein/bin/rust_shipper_native", DATA, ENDPOINT], "/workspace/vein/bin/rust_shipper_native"),
]

results = []
try:
    for name, cmd, bin_path in TARGETS:
        reset_srv()
        run_with_rusage(cmd) # warmup
        times, rsses, cpus, p99s = [], [], [], []
        last_out = ""
        last_srv = {}
        for _ in range(3):
            reset_srv()
            el, rss, cpu, out = run_with_rusage(cmd)
            st = get_srv_stats()
            times.append(el); rsses.append(rss); cpus.append(cpu); p99s.append(st["p99_ms"])
            last_out = out; last_srv = st
        med_s = statistics.median(times)
        results.append({
            "name": name,
            "median_ms": round(med_s * 1000, 1),
            "mib_per_s": round(DATA_MIB / med_s, 1),
            "rows_per_s": int(LINES / med_s),
            "p99_batch_ms": round(statistics.median(p99s), 2),
            "peak_rss_mib": round(statistics.median(rsses), 1),
            "cpu_pct": round(statistics.median(cpus), 1),
            "bin_kib": round(os.path.getsize(bin_path) / 1024.0, 1),
            "batches": last_srv.get("batches", 0),
            "wire_bytes": last_srv.get("wire_bytes", 0),
            "output": last_out,
        })
finally:
    srv.terminate()
    srv.wait()

with open("/workspace/vein/bench/results_1m_e2e.json", "w") as f:
    json.dump(results, f, indent=2)

print(f"{'Implementation':<36} {'Med(ms)':>8} {'MiB/s':>7} {'Rows/s':>10} {'p99(ms)':>8} {'RSS(MiB)':>9} {'CPU%':>6} {'Bin(KiB)':>9}")
print("-" * 102)
for r in results:
    print(f"{r['name']:<36} {r['median_ms']:>8.1f} {r['mib_per_s']:>7.1f} {r['rows_per_s']:>10,} {r['p99_batch_ms']:>8.2f} {r['peak_rss_mib']:>9.1f} {r['cpu_pct']:>6.1f} {r['bin_kib']:>9.0f}")
print("\n=== PARITY & WIRE OUTPUT ===")
for r in results:
    print(f"{r['name']:<36}: batches={r['batches']} wire={r['wire_bytes']:,}B | {r['output']}")
