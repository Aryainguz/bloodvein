#!/usr/bin/env python3
"""The one entry point for every chvein benchmark.

Without installing anything but Docker (see bench/compose.yml):

    docker compose -f bench/compose.yml run --rm --build quick

On a Linux host with the tools installed:

    python3 bench/run.py --smoke                 # 10k rows, seconds; used by CI
    python3 bench/run.py --quick                 # chvein, Vector, OTel Collector; one run each
    python3 bench/run.py                         # every suite, results in bench/results-local/
    python3 bench/run.py --out bench             # replace the published CSVs, then run bench/render.py

Every run checks HTTP statuses, compares SELECT count() with an independently computed row count,
and writes the commit, binary checksum, CPU, OS, ClickHouse version and date into each CSV row.
Only the --db database is written to, and it is dropped at the end.
"""
import argparse
import concurrent.futures
import csv
import datetime
import gzip
import hashlib
import http.client
import json
import os
import platform
import queue
import re
import shutil
import signal
import socket
import statistics
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

import render

BENCH = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BENCH)
SUITES = ["otlp", "collectors", "matrix", "workers", "batch"]
SIZES = {"10k": 10_000, "100k": 100_000, "1M": 1_000_000, "5M": 5_000_000}
FILTER = ["--min-status", "400", "--min-latency", "500", "--min-severity", "error", "--match-any"]
VECTOR, OTELCOL = "Vector 0.64.0", "OTel Collector Contrib 0.167.0"
TABLE = "otel_logs"


# --- ClickHouse -------------------------------------------------------------

def ch(sql):
    """Run one statement. Any non-2xx status is fatal and shows ClickHouse's own message."""
    req = urllib.request.Request(A.url + "/", data=sql.encode(), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.read().decode().strip()
    except urllib.error.HTTPError as e:
        raise SystemExit(f"ClickHouse HTTP {e.code} for {sql[:80]!r}: {e.read().decode()[:300]}")


def count(table=TABLE):
    if ch(f"EXISTS TABLE {A.db}.{table}") != "1":
        return 0
    return int(ch(f"SELECT count() FROM {A.db}.{table}"))


def verify(name, expected, table=TABLE):
    got = count(table)
    if got != expected:
        raise SystemExit(f"{name}: expected {expected} rows in ClickHouse, found {got}")


def wait_rows(name, expected, proc, timeout, table=TABLE):
    """Poll until all rows are visible. Used for daemons, which do not exit when done."""
    deadline = time.perf_counter() + timeout
    while (got := count(table)) < expected:
        if proc.poll() is not None:
            raise SystemExit(f"{name} exited early with status {proc.returncode}")
        if time.perf_counter() > deadline:
            raise SystemExit(f"{name}: {got}/{expected} rows after {timeout} s")
        time.sleep(0.01)
    done = time.perf_counter()
    verify(name, expected, table)  # catches duplicates
    return done


# --- Processes --------------------------------------------------------------

def run_once(cmd):
    """Run to completion. Returns wall seconds, CPU seconds, peak RSS in MiB and stdout.

    GNU time forks the command from a tiny process. Forking it from Python directly would report
    Python's own peak RSS as the minimum, because Linux carries ru_maxrss across exec().
    """
    with tempfile.NamedTemporaryFile("r") as stat, tempfile.TemporaryFile("w+") as err:
        t0 = time.perf_counter()
        p = subprocess.Popen([GNU_TIME, "-q", "-f", "%M", "-o", stat.name, *cmd],
                             stdout=subprocess.PIPE, stderr=err, text=True)
        out = p.stdout.read()
        _, status, ru = os.wait4(p.pid, 0)
        wall = time.perf_counter() - t0
        p.returncode = os.waitstatus_to_exitcode(status)
        if p.returncode != 0:
            err.seek(0)
            raise SystemExit(f"{cmd[0]} exited {p.returncode}: {err.read()[-500:]}")
        rss = int(stat.read().split()[-1]) / 1024
    return wall, ru.ru_utime + ru.ru_stime, rss, out


class Daemon:
    """A long-running collector. RSS is VmHWM just before SIGTERM; CPU covers its whole life."""

    def __init__(self, name, cmd):
        self.name, self.log = name, tempfile.TemporaryFile("w+")
        self.t0 = time.perf_counter()
        self.proc = subprocess.Popen(cmd, stdout=self.log, stderr=self.log)

    def __enter__(self):
        return self

    def wait_port(self, port):
        for _ in range(600):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                return
            except OSError:
                if self.proc.poll() is not None:
                    raise SystemExit(f"{self.name} exited early")
                time.sleep(0.05)
        raise SystemExit(f"{self.name} never listened on port {port}")

    def stop(self):
        with open(f"/proc/{self.proc.pid}/status") as f:
            rss = int(re.search(r"VmHWM:\s+(\d+)", f.read()).group(1)) / 1024
        self.proc.send_signal(signal.SIGTERM)
        _, status, ru = os.wait4(self.proc.pid, 0)
        self.proc.returncode = os.waitstatus_to_exitcode(status)
        if self.proc.returncode not in (0, -signal.SIGTERM):
            raise SystemExit(f"{self.name} exited {self.proc.returncode} on SIGTERM")
        return ru.ru_utime + ru.ru_stime, rss

    def __exit__(self, exc_type, *_):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
        if exc_type:
            self.log.seek(0)
            print(f"--- {self.name} log (tail) ---\n{self.log.read()[-2000:]}", file=sys.stderr)


# --- Provenance and output --------------------------------------------------

def sh(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT).stdout.strip()
    except OSError:
        return ""


def cpu_name():
    m = re.search(r"Model name:\s*(.+)", sh("lscpu"))
    name = m.group(1).strip() if m and m.group(1).strip() != "-" else platform.machine()
    return f"{name}, {os.cpu_count()} vCPU"


def os_name():
    try:
        pretty = platform.freedesktop_os_release()["PRETTY_NAME"]
    except OSError:
        pretty = platform.system()
    return f"{pretty}, kernel {platform.release()}, {platform.machine()}"


def provenance():
    commit = os.environ.get("GITHUB_SHA") or sh("git", "-c", f"safe.directory={ROOT}", "rev-parse", "HEAD")
    if commit and sh("git", "-c", f"safe.directory={ROOT}", "status", "--porcelain", "--untracked-files=no"):
        commit += "-dirty"
    return {
        "git_commit": commit or "unknown", "cpu": cpu_name(), "os": os_name(),
        "clickhouse_version": ch("SELECT version()"), "runs": A.runs,
        "date_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


_sha = {}


def sha256(path):
    if path not in _sha:
        with open(path, "rb") as f:
            _sha[path] = hashlib.file_digest(f, "sha256").hexdigest()
    return _sha[path]


def write_csv(filename, rows, bins):
    if not rows:
        return
    for r, b in zip(rows, bins):
        r.update(PROV, binary_sha256=sha256(b))
    path = os.path.join(A.out, filename)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def summary(walls, cpus, rsss, rows, rate_key, cpu_key):
    med = statistics.median(walls)
    return {
        "median_ms": round(med * 1000, 1), "min_ms": round(min(walls) * 1000, 1),
        "max_ms": round(max(walls) * 1000, 1), rate_key: int(rows / med),
        cpu_key: round(statistics.median(cpus), 3), "peak_rss_mib": round(statistics.median(rsss), 1),
    }


def show(label, rec):
    rate = rec.get("rows_per_s") or rec.get("rows_per_sec")
    cpu = rec.get("cpu_s", rec.get("cpu_sec"))
    print(f"  {label:<66} {rec['median_ms']:>9,.1f} ms {rate:>10,} rows/s  "
          f"CPU {cpu:>7.3f} s  RSS {rec['peak_rss_mib']:>7.1f} MiB", flush=True)


def mib(path):
    return os.path.getsize(path) / (1024 * 1024)


def tool(path, what):
    """Return path if it is there. Missing tools are an error unless skipping was asked for."""
    if os.path.isfile(path):
        return path
    if A.skip_missing:
        print(f"  SKIP {what}: {path} not found")
        return None
    raise SystemExit(f"{what}: {path} not found (see docs/benchmarks.md, or pass --skip-missing)")


# --- Datasets ---------------------------------------------------------------

SERVICES = ["api-gateway", "auth-svc", "billing-svc", "clickstack-ingest", "search-svc", "checkout-svc", "notif-svc", "worker-pool"]
PATHS = ["/api/v1/events", "/api/v1/query", "/api/v1/users/me", "/api/v1/checkout", "/api/v1/ingest/otlp", "/healthz", "/api/v1/search", "/api/v1/webhooks"]
LEVELS = ["info", "info", "info", "info", "info", "warn", "warn", "error"]
STATUSES = [200, 200, 200, 200, 200, 201, 204, 304, 400, 401, 403, 404, 429, 500, 502, 503]


def gen_logs(path, n):
    """Write n deterministic log lines (xorshift32), byte-identical on every machine."""
    seed = 0x12345678

    def rand():
        nonlocal seed
        seed ^= seed << 13 & 0xFFFFFFFF
        seed ^= seed >> 17
        seed ^= seed << 5 & 0xFFFFFFFF
        return seed

    with open(path + ".tmp", "w") as f:
        for i in range(n):
            r1, r2, r3, r4 = rand(), rand(), rand(), rand()
            status = STATUSES[r3 % 16]
            level = "error" if status >= 500 else "warn" if status >= 400 else LEVELS[r4 % 8]
            latency = 500 + r2 % 2500 if r1 % 100 == 0 else 5 + r2 % 220
            msg = ("upstream timeout while flushing batch" if status >= 500
                   else "client request rejected" if status >= 400 else "request completed ok")
            f.write(f'{{"ts":{1767150000000 + i * 3},"level":"{level}","service":"{SERVICES[r1 % 8]}",'
                    f'"trace_id":"{r4:08x}{r1:08x}","status":{status},"latency_ms":{latency},'
                    f'"user_email":"user{r3 % 50000}@example-corp.io","path":"{PATHS[r2 % 8]}","msg":"{msg}"}}\n')
    os.replace(path + ".tmp", path)


def dataset(size):
    """Generate the NDJSON file if needed and count, by parsing it, the rows the filter must keep."""
    path = os.path.join(A.data, f"logs_{size.lower()}.ndjson")
    if not os.path.exists(path):
        print(f"  generating {path}", flush=True)
        gen_logs(path, SIZES[size])
    side = path + ".expected"
    if not os.path.exists(side) or os.path.getmtime(side) < os.path.getmtime(path):
        lines = kept = 0
        with open(path) as f:
            for line in f:
                r = json.loads(line)
                lines += 1
                kept += r["status"] >= 400 or r["latency_ms"] >= 500 or r["level"] == "error"
        if lines != SIZES[size]:
            raise SystemExit(f"{path} has {lines} lines, expected {SIZES[size]}; delete it and retry")
        with open(side, "w") as f:
            f.write(str(kept))
    with open(side) as f:
        return path, int(f.read())


def compact_table():
    ch(f"DROP TABLE IF EXISTS {A.db}.{TABLE} SYNC")
    subprocess.run([A.bin, "init", "--endpoint", A.url, "--database", A.db, "--table", TABLE,
                    "--schema", "compact"], check=True, stdout=subprocess.DEVNULL)


def ship_cmd(path, fmt, comp, batch, *extra):
    return [A.bin, "ship", path, "--endpoint", A.url, "--database", A.db, "--table", TABLE,
            "--schema", "compact", "--format", fmt, "--compression", comp,
            "--batch-rows", str(batch), "--batch-bytes", "67108864", *FILTER, *extra]


def repeat(name, cmd, expected, live=True):
    walls, cpus, rsss, out = [], [], [], ""
    for _ in range(A.runs):
        if live:
            ch(f"TRUNCATE TABLE {A.db}.{TABLE}")
        wall, cpu, rss, out = run_once(cmd)
        if live:
            verify(name, expected)
        walls.append(wall), cpus.append(cpu), rsss.append(rss)
    lat = re.search(r"p50_us=(\d+) p99_us=(\d+)", out)
    p50, p99 = (round(int(v) / 1000, 1) for v in lat.groups()) if lat else ("", "")
    return walls, cpus, rsss, p50, p99


# --- Suites -----------------------------------------------------------------

def suite_matrix():
    """NDJSON file -> filter + redact -> ClickHouse: chvein, and small Go and Rust shippers."""
    b = os.environ.get("BENCH_BASELINES_DIR", os.path.join(ROOT, "bin"))
    baselines = [] if A.quick else [
        ("Go simple (encoding/json, compress/gzip)", os.path.join(b, "go_shipper")),
        ("Go tuned (goccy/go-json, klauspost gzip)", os.path.join(b, "go_shipper_tuned")),
        ("Rust simple (serde_json, flate2 miniz_oxide)", os.path.join(b, "rust_shipper")),
        ("Rust tuned (serde_json, flate2 zlib-rs, reused connection)", os.path.join(b, "rust_shipper_tuned")),
    ]
    baselines = [(n, p) for n, p in baselines if tool(p, n)]
    formats = [("RowBinary+LZ4", "rowbinary", "lz4"), ("JSON+Gzip6", "json", "gzip")]
    rows, bins = [], []
    compact_table()
    for size in A.sizes:
        path, expected = dataset(size)
        targets = [(f"chvein ({label})", A.bin, ship_cmd(path, fmt, comp, 50_000)) for label, fmt, comp in formats]
        targets += [(n, p, [p, path, A.url, A.db, "50000"]) for n, p in baselines]
        for name, binary, cmd in targets:
            walls, cpus, rsss, p50, p99 = repeat(name, cmd, expected)
            s = summary(walls, cpus, rsss, SIZES[size], "rows_per_s", "cpu_s")
            rows.append({"dataset": size, "input_lines": SIZES[size], "input_mib": round(mib(path), 2),
                         "implementation": name, **s,
                         "mib_per_s": round(mib(path) / statistics.median(walls), 1), "p50_ms": p50, "p99_ms": p99,
                         "bin_mib": round(mib(binary), 2), "ch_rows_verified": expected})
            bins.append(binary)
            show(f"[{size}] {name}", s)
    write_csv("results_live_matrix.csv", rows, bins)


VECTOR_TOML = """
data_dir = "{state}"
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
if !(status >= 400 || lat >= 500 || sev_num >= 17) {{ abort }}
. = {{
  "Timestamp": to_int!(r.ts), "SeverityText": upcase!(lvl), "SeverityNumber": sev_num,
  "ServiceName": to_string!(r.service), "TraceId": to_string!(r.trace_id), "SpanId": "",
  "StatusCode": status, "LatencyMs": lat, "Path": to_string!(r.path), "Body": to_string!(r.msg),
  "LogAttributes": encode_json({{"user_email": "[REDACTED]"}}),
}}
'''
[sinks.ch]
type = "clickhouse"
inputs = ["parse_filter"]
endpoint = "{url}"
database = "{db}"
table = "{table}"
compression = "gzip"
batch.max_events = 50000
batch.timeout_secs = 1
"""

OTEL_YAML = """
receivers:
{receiver}
processors:
  filter:
    error_mode: propagate
    logs:
      log_record:
        - 'not (attributes["status"] >= 400 or attributes["latency_ms"] >= 500 or severity_number >= SEVERITY_NUMBER_ERROR)'
  transform:
    log_statements:
      - context: log
        statements:
          - set(attributes["user_email"], "[REDACTED]")
  batch:
    send_batch_size: 50000
    timeout: {timeout}
exporters:
  clickhouse:
    endpoint: tcp://{native}?dial_timeout=10s&compress=lz4
    database: {db}
    logs_table_name: {table}
    create_schema: true
    timeout: 15s
service:
  telemetry:
    logs:
      level: error
    metrics:
      level: none
  pipelines:
    logs:
      receivers: [{receiver_name}]
      processors: [{processors}]
      exporters: [clickhouse]
"""


# The message becomes the body, so that each value is stored once and the raw line, which holds the
# address to mask, not at all.
FILELOG = """\
  filelog:
    include: ["{path}"]
    start_at: beginning
    operators:
      - type: json_parser
        timestamp:
          parse_from: attributes.ts
          layout_type: epoch
          layout: ms
        severity:
          parse_from: attributes.level
      - type: move
        from: attributes.msg
        to: body
      - type: remove
        field: attributes.ts
      - type: remove
        field: attributes.level"""


def suite_collectors():
    """The same NDJSON job on Vector and the OpenTelemetry Collector.

    Both tail files forever, so the clock stops when the last row is visible. That includes their
    startup and a final batch timer of up to 1 s. render.py therefore also reports a sustained rate
    from two sizes, (rows2 - rows1) / (time2 - time1), which cancels both.
    """
    rows, bins = [], []
    for name, exe in [(f"{OTELCOL} (filelog, filter+redact, TCP+LZ4)", "otelcol-contrib"),
                      (f"{VECTOR} (VRL filter+redact, JSON+Gzip)", "vector")]:
        binary = tool(os.path.join(A.tools, exe), name)
        for size in [s for s in A.sizes if binary and s != "5M"]:
            path, expected = dataset(size)
            walls, cpus, rsss = [], [], []
            for _ in range(A.runs):
                with tempfile.TemporaryDirectory() as tmp:
                    if exe == "vector":
                        table, cfg = TABLE, os.path.join(tmp, "vector.toml")
                        compact_table()
                        text = VECTOR_TOML.format(state=tmp, path=path, url=A.url, db=A.db, table=table)
                        cmd = [binary, "--quiet", "--config", cfg]
                    else:
                        table, cfg = "otelcol_logs", os.path.join(tmp, "otel.yaml")
                        ch(f"DROP TABLE IF EXISTS {A.db}.{table} SYNC")
                        receiver = FILELOG.format(path=path)
                        text = OTEL_YAML.format(receiver=receiver, receiver_name="filelog", timeout="1s", native=A.native,
                                                db=A.db, table=table, processors="filter, transform, batch")
                        cmd = [binary, "--config", cfg]
                    with open(cfg, "w") as f:
                        f.write(text)
                    with Daemon(name, cmd) as d:
                        walls.append(wait_rows(name, expected, d.proc, 180, table) - d.t0)
                        cpu, rss = d.stop()
                    if ch(f"SELECT count() FROM {A.db}.{table} WHERE Body LIKE '%@example-corp.io%' "
                          "OR toString(LogAttributes) LIKE '%@example-corp.io%'") != "0":
                        raise SystemExit(f"{name}: unredacted addresses reached ClickHouse")
                    cpus.append(cpu), rsss.append(rss)
            s = summary(walls, cpus, rsss, SIZES[size], "rows_per_s", "cpu_s")
            rows.append({"dataset": size, "input_lines": SIZES[size], "input_mib": round(mib(path), 2),
                         "implementation": name, **s, "mib_per_s": round(mib(path) / statistics.median(walls), 1),
                         "bin_mib": round(mib(binary), 1), "ch_rows_verified": expected})
            bins.append(binary)
            show(f"[{size}] {name}", s)
    write_csv("results_live_collectors.csv", rows, bins)


def suite_batch():
    """Batch size sweep for chvein ship."""
    size = A.sizes[0] if A.smoke else "1M"
    path, expected = dataset(size)
    compact_table()
    rows = []
    for batch in [10_000, 50_000, 100_000]:
        for fmt, comp in [("rowbinary", "lz4"), ("json", "gzip")]:
            walls, cpus, rsss, p50, p99 = repeat("batch", ship_cmd(path, fmt, comp, batch), expected)
            s = summary(walls, cpus, rsss, SIZES[size], "rows_per_sec", "cpu_sec")
            rows.append({"batch_rows": batch, "format": fmt, "compression": comp, **s,
                         "mib_per_sec": round(mib(path) / statistics.median(walls), 1), "p50_ms": p50, "p99_ms": p99})
            show(f"[{size}] batch={batch} {fmt}+{comp}", s)
    write_csv("results_batch_sweep.csv", rows, [A.bin] * len(rows))


def suite_workers():
    """chvein ship --workers scaling, with and without ClickHouse."""
    size = A.sizes[0] if A.smoke else "1M"
    path, expected = dataset(size)
    compact_table()
    rows = []
    for mode in ["dry-run", "live-ch"]:
        for n in [1, 2, 4, 8]:
            extra = ["--workers", str(n)] + (["--dry-run"] if mode == "dry-run" else [])
            walls, cpus, rsss, _, _ = repeat(
                f"{mode} workers={n}", ship_cmd(path, "rowbinary", "lz4", 100_000, *extra), expected, mode == "live-ch")
            s = summary(walls, cpus, rsss, SIZES[size], "rows_per_sec", "cpu_sec")
            rows.append({"mode": mode, "workers": n, **s, "mib_per_sec": round(mib(path) / statistics.median(walls), 1)})
            show(f"[{size}] {mode} workers={n}", s)
    write_csv("results_worker_scaling.csv", rows, [A.bin] * len(rows))


def pb_varint(v):
    out = bytearray()
    while v > 0x7F:
        out.append(v & 0x7F | 0x80)
        v >>= 7
    out.append(v)
    return bytes(out)


def pb_len(field, data): return pb_varint(field << 3 | 2) + pb_varint(len(data)) + data
def pb_str(field, s): return pb_len(field, s.encode())
def pb_kv(k, v): return pb_str(1, k) + pb_len(2, pb_str(1, v))


def otlp_request(idx, n=1000):
    """One gzipped OTLP protobuf request. Every body and user_email holds an address to redact."""
    base = 1767150000000000000 + idx * 10_000_000
    recs = bytearray()
    for j in range(n):
        num, text = [(9, "INFO"), (13, "WARN"), (17, "ERROR"), (17, "ERROR")][j & 3]
        recs += pb_len(2, b"\x09" + struct.pack("<Q", base + j * 1000) + b"\x10" + pb_varint(num) + pb_str(3, text)
                       + pb_len(5, pb_str(1, f"request {idx}-{j} handled for user{j}@example.com"))
                       + pb_len(6, pb_kv("http.response.status_code", "502" if num >= 17 else "200"))
                       + pb_len(6, pb_kv("user_email", f"user{j}@example.com"))
                       + pb_len(9, bytes(range(1, 17))) + pb_len(10, bytes(range(17, 25))))
    scope = pb_len(1, pb_str(1, "http-server") + pb_str(2, "1.0.0")) + bytes(recs)
    svc = ["checkout-svc", "api-gateway", "payments-api", "auth-svc"][idx & 3]
    return gzip.compress(pb_len(1, pb_len(1, pb_len(1, pb_kv("service.name", svc))) + pb_len(2, scope)), 1)


def send_otlp(port, payloads, senders=8):
    """Post all payloads over keep-alive connections. 429 is retried as OTLP clients do; anything else fails."""
    q = queue.Queue()
    for p in payloads:
        q.put(p)

    def worker():
        conn, throttled = http.client.HTTPConnection("127.0.0.1", port, timeout=60), 0
        while True:
            try:
                body = q.get_nowait()
            except queue.Empty:
                conn.close()
                return throttled
            while True:
                conn.request("POST", "/v1/logs", body, {"Content-Type": "application/x-protobuf",
                                                        "Content-Encoding": "gzip"})
                resp = conn.getresponse()
                resp.read()
                if resp.status == 200:
                    break
                if resp.status != 429:
                    raise SystemExit(f"/v1/logs answered HTTP {resp.status}")
                throttled += 1
                time.sleep(min(float(resp.getheader("Retry-After") or 0.05), 1.0))

    with concurrent.futures.ThreadPoolExecutor(senders) as ex:
        return sum(f.result() for f in [ex.submit(worker) for _ in range(senders)])


def suite_otlp():
    """OTLP/HTTP protobuf+gzip into the 16-column ClickStack table: chvein serve against the OTel Collector."""
    templates = [otlp_request(i) for i in range(100)]
    serve = [A.bin, "serve", "--endpoint", A.url, "--database", A.db, "--table", "otlp_chvein", "--schema", "clickstack",
             "--format", "rowbinary", "--compression", "lz4", "--batch-rows", "50000", "--batch-bytes", "33554432",
             "--flush-ms", "200", "--create-table", "--listen", "127.0.0.1:14318"]
    otel = tool(os.path.join(A.tools, "otelcol-contrib"), OTELCOL)
    targets = [("chvein serve (RowBinary+LZ4, PII redact)", A.bin, "otlp_chvein", serve)]
    if not A.quick:
        targets.append(("chvein serve (RowBinary+LZ4, no-redact)", A.bin, "otlp_chvein", serve + ["--no-redact"]))
    with tempfile.TemporaryDirectory() as tmp:
        if otel:
            cfg = os.path.join(tmp, "otel.yaml")
            receiver = "  otlp:\n    protocols:\n      http:\n        endpoint: 127.0.0.1:14318"
            with open(cfg, "w") as f:
                f.write(OTEL_YAML.format(receiver=receiver, receiver_name="otlp", timeout="200ms", native=A.native,
                                         db=A.db, table="otlp_otelcol", processors="batch"))
            targets.append((f"{OTELCOL} (no redaction, TCP+LZ4)", otel, "otlp_otelcol", [otel, "--config", cfg]))
        rows, bins = [], []
        for size in ["10k"] if A.smoke else ["100k", "1M"]:
            total = SIZES[size]
            payloads = [templates[i % 100] for i in range(total // 1000)]
            for name, binary, table, cmd in targets:
                walls, sends, cpus, rsss, throttled = [], [], [], [], 0
                for _ in range(A.runs):
                    ch(f"DROP TABLE IF EXISTS {A.db}.{table} SYNC")
                    with Daemon(name, cmd) as d:
                        d.wait_port(14318)
                        t0 = time.perf_counter()
                        throttled += send_otlp(14318, payloads)
                        sends.append(time.perf_counter() - t0)
                        walls.append(wait_rows(name, total, d.proc, 120, table) - t0)
                        cpu, rss = d.stop()
                    verify(name, total, table)
                    if "no-redact" not in name and "chvein" in name and ch(
                            f"SELECT count() FROM {A.db}.{table} WHERE Body LIKE '%@example.com%'") != "0":
                        raise SystemExit(f"{name}: unredacted addresses reached ClickHouse")
                    cpus.append(cpu), rsss.append(rss)
                s = summary(walls, cpus, rsss, total, "rows_per_sec", "cpu_sec")
                rows.append({"scale": size, "collector": name, "rows": total, **s,
                             "send_ms": round(statistics.median(sends) * 1000, 1), "http_429": throttled,
                             "bin_mib": round(mib(binary), 2), "ch_rows_verified": total})
                bins.append(binary)
                show(f"[{size}] {name}", s)
    write_csv("results_otlp_protobuf.csv", rows, bins)


def main():
    global A, PROV, GNU_TIME
    env = os.environ.get
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("suites", nargs="*", metavar="suite", help=f"any of: {', '.join(SUITES)} (default: all)")
    p.add_argument("--smoke", action="store_true", help="10k rows, one run, missing tools skipped")
    p.add_argument("--quick", action="store_true", help="one run of chvein, Vector and OTel Collector at 100k and 1M")
    p.add_argument("--runs", type=int, help="timed runs per row; the median is reported (default: 3, 1 with --quick)")
    p.add_argument("--sizes", help="NDJSON sizes for matrix and collectors (default: 100k,1M,5M)")
    p.add_argument("--bin", default=env("CHVEIN_BIN", os.path.join(ROOT, "bin", "chvein-generic")))
    p.add_argument("--url", default=env("CLICKHOUSE_URL", "http://127.0.0.1:8123"), help="ClickHouse HTTP URL")
    p.add_argument("--native", default=env("CLICKHOUSE_NATIVE"), help="ClickHouse host:port for OTelCol (default: same host, 9000)")
    p.add_argument("--db", default=env("CHVEIN_BENCH_DB", "chvein_bench"), help="database, created and dropped by this script")
    p.add_argument("--tools", default=env("BENCH_TOOLS_DIR", "/tmp/bench-tools"), help="directory with vector and otelcol-contrib")
    p.add_argument("--data", default=env("BENCH_DATA_DIR", BENCH), help="directory for generated NDJSON")
    p.add_argument("--out", default=env("BENCH_OUT_DIR"), help="where CSVs go (default: bench/results-local; temporary for --smoke)")
    p.add_argument("--skip-missing", action="store_true", help="skip implementations whose binary is missing")
    A = p.parse_args()
    A.sizes = ["10k"] if A.smoke else (A.sizes or ("100k,1M" if A.quick else "100k,1M,5M")).split(",")
    A.runs = A.runs or (1 if A.smoke or A.quick else 3)
    A.skip_missing |= A.smoke
    A.suites = A.suites or (SUITES[:3] if A.quick else SUITES)
    if bad := set(A.suites) - set(SUITES):
        p.error(f"unknown suite: {', '.join(sorted(bad))}")
    if bad := set(A.sizes) - set(SIZES):
        p.error(f"unknown size: {', '.join(sorted(bad))}")
    if A.db == "default":
        p.error("refusing to use the 'default' database, because it is dropped at the end")
    A.url = A.url.rstrip("/")
    A.native = A.native or f"{urllib.parse.urlsplit(A.url).hostname}:9000"
    A.bin = os.path.abspath(A.bin)
    if not os.path.isfile(A.bin):
        raise SystemExit(f"{A.bin} not found; build it with ./scripts/build-release.sh or set CHVEIN_BIN")
    GNU_TIME = shutil.which("time") or sys.exit("GNU time is needed to measure RSS (apt-get install time)")
    tmp_out = tempfile.TemporaryDirectory() if A.smoke and not A.out else None
    A.out = os.path.abspath(A.out or (tmp_out.name if tmp_out else os.path.join(BENCH, "results-local")))
    os.makedirs(A.out, exist_ok=True)
    os.makedirs(A.data, exist_ok=True)

    PROV = provenance()
    ch(f"DROP DATABASE IF EXISTS {A.db} SYNC")
    ch(f"CREATE DATABASE {A.db}")
    try:
        for name in A.suites:
            print(f"\n== {name}: {globals()[f'suite_{name}'].__doc__.splitlines()[0]}", flush=True)
            globals()[f"suite_{name}"]()
    finally:
        ch(f"DROP DATABASE IF EXISTS {A.db} SYNC")
    print("\n" + render.console(A.out))
    print("\n".join(f"{k + ':':<20}{v}" for k, v in {**PROV, "chvein sha256": sha256(A.bin)}.items()))
    print("OK: every run returned the expected row count" + ("" if tmp_out else f". CSVs are in {A.out}"))


if __name__ == "__main__":
    main()
