#!/usr/bin/env python3
"""Live failure tests for `chvein serve`: outages, hangs, refused rows, full queues and shutdown.

A small proxy stands in front of the real ClickHouse and misbehaves on demand, so each test ends by
counting rows in a real table. CHVEIN_BIN and CHVEIN_TEST_CH_URL mean the same as in
bench/e2e_live_clickhouse.py. Standard library only.
"""
import concurrent.futures
import gzip
import http.client
import json
import os
import shutil
import signal
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler

CH_URL = os.environ.get("CHVEIN_TEST_CH_URL", os.environ.get("CLICKHOUSE_URL", "http://127.0.0.1:8123"))
CHVEIN = os.environ.get("CHVEIN_BIN", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "bin", "chvein-native")))
DB = os.environ.get("CHVEIN_E2E_DB", "chvein_live_serve")
PORT = int(os.environ.get("CHVEIN_E2E_PORT", "14400"))
NOW = time.time_ns()
DAY = 86400 * 10**9
SECRET = "s3cret-pw"
TMP = tempfile.mkdtemp(prefix="chvein-serve-")

# What the OpenTelemetry Collector exporter created before EventName existed.
OLD_OTEL = """CREATE TABLE {t} (
  Timestamp DateTime64(9) CODEC(Delta(8), ZSTD(1)), TimestampTime DateTime DEFAULT toDateTime(Timestamp),
  TraceId String, SpanId String, TraceFlags UInt8, SeverityText LowCardinality(String), SeverityNumber UInt8,
  ServiceName LowCardinality(String), Body String, ResourceSchemaUrl LowCardinality(String),
  ResourceAttributes Map(LowCardinality(String), String), ScopeSchemaUrl LowCardinality(String), ScopeName String,
  ScopeVersion LowCardinality(String), ScopeAttributes Map(LowCardinality(String), String),
  LogAttributes Map(LowCardinality(String), String)
) ENGINE = MergeTree PARTITION BY toDate(TimestampTime) ORDER BY (ServiceName, TimestampTime, Timestamp)"""
HYPERDX = """CREATE TABLE {t} (
  Timestamp DateTime64(9), TraceId String, SpanId String, TraceFlags UInt8, SeverityText LowCardinality(String),
  SeverityNumber UInt8, ServiceName LowCardinality(String), Body String, ResourceSchemaUrl LowCardinality(String),
  ResourceAttributes Map(LowCardinality(String), String), ScopeSchemaUrl LowCardinality(String), ScopeName String,
  ScopeVersion LowCardinality(String), ScopeAttributes Map(LowCardinality(String), String),
  LogAttributes Map(LowCardinality(String), String), EventName String,
  `__hdx_materialized_k8s.pod.name` LowCardinality(String) MATERIALIZED ResourceAttributes['k8s.pod.name'],
  LogAttributeItems Array(String) ALIAS arrayMap((k, v) -> concat(k, '=', v), mapKeys(LogAttributes), mapValues(LogAttributes))
) ENGINE = MergeTree PARTITION BY toDate(Timestamp) ORDER BY (ServiceName, Timestamp)"""


def ch(sql):
    with urllib.request.urlopen(urllib.request.Request(CH_URL, data=sql.encode(), method="POST"), timeout=30) as r:
        return r.read().decode().strip()


def count(table, what="count()"):
    return int(ch(f"SELECT {what} FROM {DB}.{table}"))


def wait_for(check, timeout, what):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if check():
            return
        time.sleep(0.1)
    raise AssertionError(f"timed out after {timeout} s waiting for {what}")


class FakeClickHouse:
    """Forwards to the real server in mode "ok"; "503", "404", "hang" and "slow" do what they say."""

    def __init__(self):
        self.mode = "ok"
        fake = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                pass

            def answer(self, status, body, code=None):
                self.send_response(status)
                if code:
                    self.send_header("X-ClickHouse-Exception-Code", str(code))
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                mode = fake.mode
                if mode == "hang":
                    while fake.mode == "hang":
                        time.sleep(0.05)
                    self.close_connection = True
                    return
                if mode == "503":
                    return self.answer(503, b"upstream \"down\"\n")
                if mode == "404":
                    return self.answer(404, b"Code: 60. DB::Exception: Table x does not exist. (UNKNOWN_TABLE)", 60)
                if mode == "slow":
                    time.sleep(0.5)
                headers = {k: v for k, v in self.headers.items() if k.lower() in ("content-encoding", "content-type")}
                req = urllib.request.Request(CH_URL.rstrip("/") + self.path, data=body, method="POST", headers=headers)
                try:
                    with urllib.request.urlopen(req, timeout=30) as r:
                        self.answer(r.status, r.read())
                except urllib.error.HTTPError as e:
                    self.answer(e.code, e.read(), e.headers.get("X-ClickHouse-Exception-Code"))

        class Server(socketserver.ThreadingMixIn, socketserver.TCPServer):
            allow_reuse_address = True
            daemon_threads = True

            def handle_error(self, *_):
                pass  # chvein hanging up on a hung request is part of the tests

        self.server = Server(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


class Serve:
    ports = iter(range(PORT, PORT + 100))
    lock = threading.Lock()

    def __init__(self, table, ddl=None, server="", batch="", retry="", create=True):
        with Serve.lock:
            self.port = next(Serve.ports)
        self.table = table
        self.fake = FakeClickHouse()
        if ddl:
            ch(ddl.format(t=f"{DB}.{table}"))
        self.dir = os.path.join(TMP, table)
        os.makedirs(self.dir, exist_ok=True)
        cfg = os.path.join(self.dir, "chvein.toml")
        with open(cfg, "w") as f:
            f.write(f'[server]\nhost = "127.0.0.1"\nport = {self.port}\n{server}\n'
                    f'[clickhouse]\nendpoint = "{self.fake.url}"\ndatabase = "{DB}"\ntable = "{table}"\npassword = "{SECRET}"\n'
                    f'[batch]\nflush_interval_ms = 100\n{batch}\n[retry]\nmax_backoff_ms = 500\n{retry}\n')
        self.log_path = os.path.join(self.dir, "log")
        args = [CHVEIN, "serve", "--config", cfg] + ([] if ddl or not create else ["--create-table"])
        with open(self.log_path, "wb") as log:
            self.proc = subprocess.Popen(args, stdout=log, stderr=log)

    def up(self):
        def ready():
            if self.proc.poll() is not None:
                raise AssertionError(f"serve exited {self.proc.returncode}: {self.log()}")
            try:
                return self.get("/healthz")[0] == 200
            except OSError:
                return False
        wait_for(ready, 10, "serve to start")
        return self

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            conn.request(method, path, body, headers or {})
            r = conn.getresponse()
            return r.status, r.read().decode(), dict(r.getheaders())
        finally:
            conn.close()

    def get(self, path):
        return self.request("GET", path)

    def post(self, records):
        return self.request("POST", "/v1/logs", *payload(records))

    def send(self, records):
        status, body, _ = self.post(records)
        assert status == 200, (status, body)

    def metric(self, name):
        for line in self.get("/metrics")[1].splitlines():
            if line.startswith(f"chvein_{name} "):
                return int(line.split()[1])
        raise AssertionError(f"no metric chvein_{name}")

    def log(self):
        with open(self.log_path) as f:
            return f.read()

    def events(self):
        return [json.loads(x) for x in self.log().splitlines()]

    def stop(self, timeout=20):
        """SIGTERM; returns (exit code, seconds it took)."""
        t0 = time.time()
        self.proc.send_signal(signal.SIGTERM)
        self.proc.wait(timeout)
        assert SECRET not in self.log(), "password in the log"
        return self.proc.returncode, time.time() - t0


def record(body, ns=NOW, **extra):
    return {"timeUnixNano": str(ns), "severityNumber": 9, "severityText": "INFO", "body": {"stringValue": body}, **extra}


def payload(records):
    doc = {"resourceLogs": [{"resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "svc"}}]},
                             "scopeLogs": [{"logRecords": records}]}]}
    return gzip.compress(json.dumps(doc).encode(), 1), {"Content-Type": "application/json", "Content-Encoding": "gzip"}


def cli(*args):
    return subprocess.run([CHVEIN, *args], capture_output=True, text=True, timeout=60)


def test_outage_loses_nothing():
    s = Serve("outage").up()
    s.send([record(f"r{i}") for i in range(10)])
    wait_for(lambda: count("outage") == 10, 10, "the first rows")
    s.fake.mode = "503"
    sent = 10
    for step in range(50):  # 5 s: a broken proxy, then a missing table
        if step == 30:
            s.fake.mode = "404"
        s.send([record(f"r{sent + i}") for i in range(20)])
        sent += 20
        time.sleep(0.1)
    status, body, _ = s.get("/readyz")
    assert status == 200 and "degraded" in body, (status, body)
    s.fake.mode = "ok"
    wait_for(lambda: count("outage") >= sent, 10, "rows sent during the outage")
    assert count("outage", "uniqExact(Body)") == sent == count("outage")
    assert s.metric("rows_lost_total") == 0 and s.metric("rows_delivered_total") == sent
    assert s.metric("retries_total") > 0 and s.metric("last_success_timestamp_seconds") >= NOW // 10**9
    code, _ = s.stop()
    events = s.events()  # every line parses, although the error text has quotes in it
    failing = [e for e in events if e["msg"] == "insert_failed_retrying"]
    assert failing and 'HTTP 503 upstream "down"' in failing[0]["detail"], failing
    assert len(failing) < 5, f"{len(failing)} lines for one outage"
    assert any(e["msg"] == "clickhouse_recovered" for e in events)
    assert abs(events[0]["ts_ms"] - time.time() * 1000) < 600_000, events[0]
    assert code == 0, code


def test_hang_and_sigterm():
    # Without a DLQ the loss is counted and the exit code says so.
    s = Serve("hang", server="drain_timeout_ms = 2500").up()
    s.fake.mode = "hang"
    for i in range(3):
        s.send([record(f"r{i}")] * 7)
        time.sleep(0.3)
    code, took = s.stop()
    assert code == 1 and took < 3.5, (code, took)
    lost = [e for e in s.events() if e["msg"] == "rows_lost_at_shutdown"]
    assert lost and lost[0]["detail"].startswith("21 acknowledged rows"), s.log()

    # With one, everything is there, and replay reads the encoding from the file names.
    dlq = os.path.join(TMP, "hang_dlq")
    s = Serve("hang2", server="drain_timeout_ms = 2500", retry=f'dlq_path = "{dlq}"').up()
    s.fake.mode = "hang"
    for i in range(3):
        s.send([record(f"r{i}")] * 7)
        time.sleep(0.3)
    code, took = s.stop()
    assert code == 0 and took < 3.5, (code, took, s.log())
    names = os.listdir(dlq)
    assert names and all(n.endswith(".rowbinary.lz4.dlq") for n in names), names
    r = cli("dlq-replay", dlq, "--endpoint", CH_URL, "--database", DB, "--table", "hang2")
    assert r.returncode == 0, r
    assert count("hang2") == 21 and os.listdir(dlq) == []


def test_request_timeout():
    s = Serve("timeout")
    s.up()
    s.fake.mode = "slow"
    s.send([record("slow")])
    wait_for(lambda: count("timeout") == 1, 5, "a slow insert")
    assert s.stop()[0] == 0
    # clickhouse.timeout_ms ends a hung request, so delivery resumes by itself.
    s = Serve("timeout2")
    s.up()
    s.stop()
    cfg = os.path.join(s.dir, "chvein.toml")
    with open(cfg) as f:
        text = f.read().replace("[clickhouse]\n", "[clickhouse]\ntimeout_ms = 1000\n")
    with open(cfg, "w") as f:
        f.write(text)
    with open(s.log_path, "wb") as log:
        s.proc = subprocess.Popen([CHVEIN, "serve", "--config", cfg], stdout=log, stderr=log)
    s.up()
    s.fake.mode = "hang"
    s.send([record("x")])
    wait_for(lambda: "timed out after 1000 ms" in s.log(), 5, "the timeout to be logged")
    s.fake.mode = "ok"
    wait_for(lambda: count("timeout2") == 1, 5, "delivery after the hang")
    assert s.stop()[0] == 0


def test_unwritable_dlq():
    blocked = os.path.join(TMP, "a_file")
    open(blocked, "w").close()
    s = Serve("dlq_bad", retry=f'dlq_path = "{blocked}/dlq"')
    assert s.proc.wait(10) == 1
    assert "cannot write to the DLQ directory" in s.log(), s.log()

    # It can also break later: rows it should have taken count as lost, and the queue moves on.
    dlq = os.path.join(TMP, "breaks_later")
    ddl = OLD_OTEL.replace("LogAttributes Map(LowCardinality(String), String)\n",
                           "LogAttributes Map(LowCardinality(String), String), CONSTRAINT c CHECK Body != 'poison'\n")
    s = Serve("dlq_later", ddl=ddl, retry=f'dlq_path = "{dlq}"').up()
    s.send([record("poison"), record("a")])
    wait_for(lambda: count("dlq_later") == 1 and len(os.listdir(dlq)) == 1, 10, "one row in each place")
    assert s.metric("rows_lost_total") == 0 and s.metric("rows_failed_total") == 1
    # A permanently refused file stays, and replay says why.
    r = cli("dlq-replay", dlq, "--endpoint", CH_URL, "--database", DB, "--table", "dlq_later")
    assert r.returncode == 1 and "Constraint" in r.stderr and len(os.listdir(dlq)) == 1, r
    shutil.rmtree(dlq)
    open(dlq, "w").close()
    for i in range(3):
        s.send([record("poison"), record(f"b{i}")])
        wait_for(lambda: count("dlq_later") == 2 + i, 10, "good rows despite the broken DLQ")
    wait_for(lambda: s.metric("rows_lost_total") == 3, 5, "lost rows in the metrics")
    assert s.metric("queue_depth") == 0 and s.metric("queue_bytes") == 0 and s.metric("checkpoint_halted") == 1
    s.stop()
    assert "cannot write to DLQ" in s.log(), s.log()


def test_partition_poison():
    old = [record(f"day{d}", NOW - d * DAY) for d in range(150)]
    s = Serve("partitions", batch="flush_interval_ms = 500").up()
    s.send([record(f"a{i}") for i in range(10)])
    s.send(old)
    s.send([record(f"b{i}") for i in range(10)])
    wait_for(lambda: count("partitions") >= 170, 15, "rows over 150 days, and their neighbours")
    assert count("partitions") == 170 and s.metric("rows_failed_total") == 0
    assert s.stop()[0] == 0
    # `chvein otlp` sends one file as one insert.
    path = os.path.join(TMP, "old.json")
    with open(path, "wb") as f:
        f.write(payload(old)[0])
    r = cli("otlp", path, "--endpoint", CH_URL, "--database", DB, "--table", "partitions")
    assert r.returncode == 0 and count("partitions") == 320, (r, count("partitions"))


def test_other_table_layouts():
    for fmt in ("rowbinary", "json"):
        for name, ddl in (("old", OLD_OTEL), ("hdx", HYPERDX)):
            t = f"layout_{name}_{fmt}"
            s = Serve(t, ddl=ddl, batch=f'format = "{fmt}"').up()
            s.send([record("hello", eventName="login", attributes=[{"key": "k", "value": {"stringValue": "v"}}])])
            wait_for(lambda: count(t) == 1, 10, f"a row in {t}: {s.log()}")
            got = json.loads(ch(f"SELECT * FROM {DB}.{t} FORMAT JSONEachRow"))
            assert got["Body"] == "hello" and got["ServiceName"] == "svc" and got["LogAttributes"]["k"] == "v", got
            event = got["EventName"] if name == "hdx" else got["LogAttributes"].get("event.name")
            assert event == "login", got
            assert s.stop()[0] == 0


def test_backpressure_and_recovery():
    s = Serve("backpressure", server="max_queue_rows = 100").up()
    s.fake.mode = "503"
    accepted = refused = 0
    for i in range(20):
        status, _, headers = s.post([record(f"r{i}-{j}") for j in range(10)])
        if status == 200:
            accepted += 10
        else:
            assert status == 429 and int(headers["Retry-After"]) > 0, (status, headers)
            refused += 1
    assert accepted == 100 and refused == 10, (accepted, refused)
    assert s.get("/readyz")[0] == 503
    s.fake.mode = "ok"
    wait_for(lambda: s.post([record("again")])[0] == 200, 10, "room in the queue")
    wait_for(lambda: count("backpressure") >= 101, 10, "all accepted rows")
    assert count("backpressure") == 101 and s.get("/readyz")[0] == 200
    assert s.stop()[0] == 0


def test_body_limit():
    s = Serve("body", server="max_body_bytes = 8000000").up()
    doc = json.dumps({"resourceLogs": [{"scopeLogs": [{"logRecords": [record("x" * 7_000_000)]}]}]}).encode()
    status, body, _ = s.request("POST", "/v1/logs", doc, {"Content-Type": "application/json"})
    assert status == 200, (status, body)
    conn = http.client.HTTPConnection("127.0.0.1", s.port, timeout=10)
    conn.putrequest("POST", "/v1/logs")
    conn.putheader("Content-Length", "8000001")
    conn.endheaders()
    assert conn.getresponse().status == 413
    assert '{endpoint="/v1/logs",status="413"} 1' in s.get("/metrics")[1]
    wait_for(lambda: count("body", "max(length(Body))") == 7_000_000, 10, "the large row")
    assert s.stop()[0] == 0


def test_memory_bound():
    if not os.path.exists("/proc/self/status"):
        return "skipped: needs /proc"
    s = Serve("memory", server="drain_timeout_ms = 1000").up()
    s.fake.mode = "hang"
    noise = os.urandom(3 * 2**20).hex()  # does not compress away in the queue
    statuses = []

    def client(n):
        for i in range(12):
            size = 2**20 if n % 2 else 2**14
            body, headers = payload([record(noise[(n * 4099 + i * 977 + k * 131):][:size]) for k in range(4 if n % 2 else 200)])
            try:
                statuses.append(s.request("POST", "/v1/logs", body, headers)[0])
            except OSError:
                statuses.append(0)  # refused before the whole body was sent

    with concurrent.futures.ThreadPoolExecutor(16) as pool:
        list(pool.map(client, range(16)))
    with open(f"/proc/{s.proc.pid}/status") as f:
        peak = next(int(x.split()[1]) for x in f if x.startswith("VmHWM")) // 1024
    assert 200 in statuses and 429 in statuses, statuses
    assert peak < 256, f"peak RSS {peak} MiB"
    held = s.metric("queue_bytes") >> 20
    code, took = s.stop()
    assert code == 1 and took < 3, (code, took)
    return f"peak RSS {peak} MiB with {held} MiB queued"


def main():
    ch(f"DROP DATABASE IF EXISTS {DB}")
    ch(f"CREATE DATABASE {DB}")
    tests = [(n, f) for n, f in globals().items() if n.startswith("test_") and (len(sys.argv) < 2 or n in sys.argv[1:])]
    failed = 0
    t0 = time.time()

    def run(item):
        try:
            return item[0], item[1](), None
        except Exception:
            return item[0], None, traceback.format_exc()

    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for name, note, err in pool.map(run, tests):
            print(f"{'FAIL' if err else 'ok  '} {name}{f' ({note})' if note else ''}", flush=True)
            if err:
                failed += 1
                print(err, flush=True)
    print(f"{len(tests) - failed}/{len(tests)} passed in {time.time() - t0:.0f} s", flush=True)
    if not failed:
        ch(f"DROP DATABASE {DB}")
        shutil.rmtree(TMP, ignore_errors=True)
    else:
        print(f"logs kept in {TMP}", flush=True)
    os._exit(1 if failed else 0)


if __name__ == "__main__":
    main()
