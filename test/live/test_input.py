#!/usr/bin/env python3
"""Live tests for everything chvein reads: files, patterns, rotation, stdin and log formats.

Environment, as for bench/e2e_live_clickhouse.py: CHVEIN_BIN, CHVEIN_TEST_CH_URL.
Uses its own database (CHVEIN_INPUT_DB, default chvein_input) and drops it at the end.
"""
import http.server
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

CH_URL = os.environ.get("CHVEIN_TEST_CH_URL", os.environ.get("CLICKHOUSE_URL", "http://127.0.0.1:8123"))
CHVEIN = os.environ.get("CHVEIN_BIN", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "bin", "chvein-native")))
DB = os.environ.get("CHVEIN_INPUT_DB", "chvein_input")
PORT = int(os.environ.get("CHVEIN_INPUT_PORT", "14348"))
DEST = ["--endpoint", CH_URL, "--database", DB, "--table", "otel_logs"]
MIB = 1048576

tmp = tempfile.mkdtemp(prefix="chvein_input_")
os.chmod(tmp, 0o755)


def ch(sql):
    req = urllib.request.Request(CH_URL + "/", data=sql.encode(), method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode().strip()


def rows(where="1"):
    out = ch(f"SELECT * FROM {DB}.otel_logs WHERE {where} ORDER BY Timestamp, Body FORMAT JSONEachRow "
             "SETTINGS output_format_json_quote_64bit_integers=0, session_timezone='UTC'")
    return [json.loads(x) for x in out.splitlines()]


def count(expr="count()"):
    return int(ch(f"SELECT {expr} FROM {DB}.otel_logs"))


def reset():
    ch(f"TRUNCATE TABLE {DB}.otel_logs")


def path(name):
    return os.path.join(tmp, name)


def write(name, data):
    p = path(name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode())
    return p


def msgs(first, last, pad=""):
    return "".join(json.dumps({"ts": 1767170400000 + i, "msg": f"m{i}", "pad": pad}) + "\n" for i in range(first, last))


def ship(*args, dest=DEST, stdin=None):
    return subprocess.run([CHVEIN, "ship", *args, *dest], input=stdin, capture_output=True, timeout=60)


def report(p):
    """The counters of the report line, without timings and batch boundaries."""
    keys = ("lines_read", "parsed", "matched", "dropped", "malformed", "bytes_in", "bytes_out", "dlq", "failed")
    found = dict(re.findall(r"(\w+)=(\d+)", p.stdout.decode()))
    return {k: int(found[k]) for k in keys}


def rejected(directory):
    if not os.path.isdir(directory):
        return b""
    names = [n for n in os.listdir(directory) if n.endswith(".rejected")]
    names.sort(key=lambda n: [int(x) for x in re.findall(r"\d+", n)])
    return b"".join(open(os.path.join(directory, n), "rb").read() for n in names)


def wait_for(what, check, timeout=20):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if check():
            return
        time.sleep(0.05)
    raise AssertionError(f"timed out waiting for {what}")


class Serve:
    def __init__(self, *args, **popen):
        self.log = path(f"serve-{time.time_ns()}.log")
        with open(self.log, "wb") as f:
            self.proc = subprocess.Popen(
                [CHVEIN, "serve", "--listen", f"127.0.0.1:{PORT}", "--flush-ms", "100", *args, *DEST],
                stdout=f, stderr=f, **popen)

    def text(self):
        return open(self.log, errors="replace").read()

    def stop(self):
        self.proc.send_signal(signal.SIGTERM)
        assert self.proc.wait(timeout=15) == 0, self.text()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
        if exc[0]:
            print(self.text()[-3000:])


def test_formats():
    try:
        import structlog
        out = io.StringIO()
        structlog.configure(
            processors=[structlog.processors.add_log_level, structlog.processors.TimeStamper(fmt="iso"),
                        structlog.processors.dict_tracebacks, structlog.processors.JSONRenderer()],
            logger_factory=structlog.PrintLoggerFactory(out))
        log = structlog.get_logger()
        log.warning("real structlog", user_id=42, tags=["a", "b"])
        try:
            1 / 0
        except ZeroDivisionError:
            log.exception("structlog failure")
        real = out.getvalue()
        assert len(real.splitlines()) == 2, real
    except ImportError:
        print("  structlog is not installed; using a recorded sample")
        real = ('{"user_id": 42, "tags": ["a", "b"], "event": "real structlog", "level": "warning", "timestamp": "2025-12-31T08:40:00.123456Z"}\n'
                '{"exception": [{"exc_type": "ZeroDivisionError"}], "event": "structlog failure", "level": "error", "timestamp": "2025-12-31T08:40:01.123456Z"}\n')
    docker = lambda text, stream="stdout": json.dumps({"log": text, "stream": stream, "time": "2025-12-31T08:40:00.000000009Z"}) + "\n"
    big = "z" * 40000
    samples = real + "".join([
        # pino, zap (production config), logback (logstash encoder), nginx log_format escape=json
        '{"level":50,"time":1767170400123,"pid":7,"hostname":"web-1","err":{"type":"Error","message":"x"},"msg":"from pino"}\n',
        '{"level":"error","ts":1767170400.123456,"logger":"pay","caller":"api/x.go:10","msg":"from zap","trace_id":"t1","span_id":"s1","stacktrace":"main.main\\n\\t/x.go:1"}\n',
        '{"@timestamp":"2025-12-31T09:40:00.123+01:00","@version":"1","message":"from logback","logger_name":"com.acme.App","thread_name":"main","level":"WARN","level_value":30000}\n',
        '{"time_iso8601":"2025-12-31T08:40:00+00:00","remote_addr":"10.1.2.3","request":"GET /x HTTP/1.1","status":"502","request_time":"0.005","http_user_agent":"curl"}\n',
        docker("docker text for bob@corp.io\n", "stderr"),
        docker('{"level":"info","msg":"docker json","n":1}\n'),
        docker("split " + big[:16378]), docker(big[16378:32762]), docker(big[32762:] + "\n"),
        "2025-12-31T08:40:00.5Z stdout F cri text\n",
        '2025-12-31T08:40:00.5+01:00 stderr F {"level":"error","message":"cri json","k":{"a":[1, 2]}}\n',
        "2025-12-31T08:40:00.5Z stdout P cri \n", "2025-12-31T08:40:00.5Z stderr F between\n", "2025-12-31T08:40:00.5Z stdout F joined\n",
    ])
    samples += '{"time":"2025-12-31T08:40:00Z","level":"INFO","msg":"from slog","order":"A1"}\n'
    f = write("formats.log", samples)
    for mode in ("1", "3"):
        for fmt in (["--format", "json", "--compression", "gzip"], ["--format", "rowbinary", "--compression", "lz4"]):
            reset()
            p = ship(f, "--workers", mode, *fmt)
            assert p.returncode == 0 and report(p)["malformed"] == 0, p
            by_body = {r["Body"]: r for r in rows()}
            assert len(by_body) == 14, sorted(b[:60] for b in by_body)

            r = by_body["real structlog"]
            assert r["SeverityText"] == "WARN" and r["LogAttributes"] == {"user_id": "42", "tags": '["a","b"]'}, r
            assert "ZeroDivisionError" in by_body["structlog failure"]["LogAttributes"]["exception"]
            r = by_body["from pino"]
            assert r["SeverityText"] == "ERROR" and r["Timestamp"] == "2025-12-31 08:40:00.123000000", r
            assert r["LogAttributes"] == {"pid": "7", "hostname": "web-1", "err": '{"type":"Error","message":"x"}'}, r
            assert by_body["from slog"]["LogAttributes"] == {"order": "A1"}
            r = by_body["from zap"]
            assert (r["ServiceName"], r["TraceId"], r["SpanId"]) == ("pay", "t1", "s1"), r
            assert r["Timestamp"] == "2025-12-31 08:40:00.123456000", r
            r = by_body["from logback"]
            assert r["SeverityText"] == "WARN" and r["Timestamp"] == "2025-12-31 08:40:00.123000000", r
            assert r["LogAttributes"]["logger_name"] == "com.acme.App", r
            r = next(x for b, x in by_body.items() if b.startswith('{"time_iso8601"'))
            assert r["LogAttributes"]["http.response.status_code"] == "502", r
            assert r["LogAttributes"]["request_time"] == "0.005" and json.loads(r["Body"])["remote_addr"] == "10.1.2.3", r
            r = by_body["docker text for [REDACTED]"]
            assert r["LogAttributes"] == {"log.iostream": "stderr"} and r["Timestamp"].endswith("000000009"), r
            assert by_body["docker json"]["LogAttributes"] == {"n": "1", "log.iostream": "stdout"}
            assert "split " + big in by_body
            assert by_body["cri json"]["LogAttributes"] == {"k": '{"a":[1,2]}', "log.iostream": "stderr"}
            assert by_body["cri json"]["Timestamp"] == "2025-12-31 07:40:00.500000000"
            assert "cri joined" in by_body and "between" in by_body and "cri text" in by_body

    plain = write("plain.log", "one\n[]\n")
    assert ship(plain).returncode == 1
    reset()
    p = ship(plain, "--raw-text")
    assert p.returncode == 0 and sorted(r["Body"] for r in rows()) == ["[]", "one"], p
    reset()
    p = ship(plain, "--config", write("raw.toml", "[batch]\nraw_text = true\n"))
    assert p.returncode == 0 and count() == 2, p

    # The compact table has one JSON string for every attribute.
    dest = ["--endpoint", CH_URL, "--database", DB, "--table", "compact_logs", "--schema", "compact"]
    subprocess.run([CHVEIN, "init", *dest], check=True, capture_output=True)
    extra = write("compact.log", '{"event":"e","user_id":42,"user_email":"bob@corp.io","ctx":{"password":"hunter2","a":[1]}}\n')
    assert ship(extra, dest=dest).returncode == 0
    attrs = json.loads(ch(f"SELECT LogAttributes FROM {DB}.compact_logs FORMAT TSVRaw"))
    assert attrs["user_id"] == "42" and attrs["user_email"] == "[REDACTED]", attrs
    assert json.loads(attrs["ctx"]) == {"password": "[REDACTED]", "a": [1]}, attrs
    print("[PASS] formats: structlog, pino, zap, logback, nginx, Docker, CRI, --raw-text")


def test_symlinks():
    target = write("real/one.log", msgs(0, 500))
    link = path("current.log")
    os.symlink(target, link)
    for workers in ("1", "2"):
        reset()
        ckpt = path(f"link-{workers}.ckpt")
        p = ship(link, "--workers", workers, "--checkpoint", ckpt)
        assert p.returncode == 0 and count() == 500, p
        assert report(ship(link, "--workers", workers, "--checkpoint", ckpt))["lines_read"] == 0
    # Another target is another file, even though it is longer than the saved offset.
    os.remove(link)
    os.symlink(write("real/two.log", msgs(1000, 1700)), link)
    for workers in ("1", "2"):
        assert report(ship(link, "--workers", workers, "--checkpoint", path(f"link-{workers}.ckpt")))["lines_read"] == 700

    reset()
    with Serve("--tail", link) as s:
        wait_for("symlink target", lambda: count() == 700)
        os.symlink(write("real/three.log", msgs(2000, 2100)), path("next.log"))
        os.replace(path("next.log"), link)
        wait_for("new symlink target", lambda: count() == 800)
        s.stop()
    print("[PASS] symlinks: ship serial, ship parallel, serve tail, changed target")


def test_rotation():
    """20 MB unread when the file is renamed, then a hard kill in the middle of the rotation."""
    reset()
    log, ckpt = path("rot/app.log"), path("rot/state.json")
    write("rot/app.log", msgs(0, 100))
    args = ["--tail", log, "--checkpoint", ckpt]
    with Serve(*args) as s:
        wait_for("first rows", lambda: count() == 100)
        old = open(log, "a")
        old.write(msgs(100, 40000, "p" * 480))
        old.flush()
        assert os.path.getsize(log) > 20_000_000
        os.rename(log, log + ".1")
        write("rot/app.log", msgs(50000, 50100))
        # The writer reopens a little later than logrotate renames.
        old.write(msgs(40000, 40050))
        old.close()
        wait_for("both files", lambda: count() == 40150)
        assert count("uniqExact(Body)") == 40150

        with open(log, "a") as f:
            f.write(msgs(50100, 70000, "q" * 480))
        time.sleep(0.05)
        s.proc.kill()
        s.proc.wait()
    # Two more rotations while nothing is running.
    os.rename(log + ".1", log + ".3")
    os.rename(log, log + ".2")
    write("rot/app.log.1", msgs(70000, 70100))
    write("rot/app.log", msgs(80000, 80100))
    with Serve(*args) as s:
        wait_for("everything after a restart", lambda: count("uniqExact(Body)") == 40050 + 20000 + 200)
        s.stop()

    # Renamed right after a burst of many short lines.
    reset()
    log = write("rot/burst.log", "")
    with Serve("--tail", log) as s:
        time.sleep(0.3)
        with open(log, "a") as f:
            f.write(msgs(0, 150000, "x" * 40))
        os.rename(log, log + ".1")
        write("rot/burst.log", msgs(200000, 200010))
        wait_for("the whole burst", lambda: count() == 150010)
        assert count("uniqExact(Body)") == 150010
        s.stop()

    # copytruncate
    reset()
    log = write("rot/copy.log", msgs(0, 50))
    with Serve("--tail", log) as s:
        wait_for("rows before copytruncate", lambda: count() == 50)
        os.truncate(log, 0)
        with open(log, "a") as f:
            f.write(msgs(100, 300))
        wait_for("rows after copytruncate", lambda: count() == 250)
        s.stop()
    print("[PASS] rotation: 20 MB backlog, late writes, restart between rotations, copytruncate")


def test_glob_and_unreadable():
    reset()
    for name in ("a.log", "b.log", "secret.log"):
        write(f"pods/{name}", msgs(0, 10))
    write("pods/a.txt", msgs(0, 10))
    os.symlink(path("pods/nowhere"), path("pods/dangling.log"))
    os.chmod(path("pods"), 0o755)
    os.chmod(path("pods/secret.log"), 0)
    # Root reads everything, so the test drops privileges to meet a real EACCES.
    popen = {"user": 65534, "group": 65534} if os.geteuid() == 0 else {}
    with Serve("--tail", path("missing.log"), "--tail", path("pods/*.log"), **popen) as s:
        wait_for("readable files", lambda: count() == 20)
        write("pods/new.log", msgs(100, 105))
        write("missing.log", msgs(200, 205))
        wait_for("files that appeared later", lambda: count() == 30)
        assert s.text().count(f"path={path('pods/secret.log')} ") == 1, s.text()
        assert s.text().count(f"path={path('missing.log')} ") == 1, s.text()
        os.chmod(path("pods/secret.log"), 0o644)
        wait_for("file made readable", lambda: count() == 40)
        s.stop()
    print("[PASS] patterns: new files picked up; unreadable and missing files logged once and retried")


def test_long_lines_and_parity():
    long = b'{"msg":"' + b"x" * (3 * MIB) + b'"}'
    fits = b'{"msg":"' + b"y" * (MIB - 10) + b'"}'
    assert len(fits) == MIB
    data = (msgs(0, 3000).encode() + b"\r\n\n" + long + b"\n" + fits + b"\r\n" + b'{"msg":"crlf"}\r\n\r\n'
            + b"broken \xff token=abc123def\n" + msgs(3000, 60000).encode() + long + b"\nlast broken")
    f = write("mixed.ndjson", data)
    base = None
    for mode in (["1"], ["2"], ["5"], None):
        reset()
        name = mode[0] if mode else "stdin"
        dlq, ckpt = path(f"dlq-{name}"), path(f"mixed-{name}.ckpt")
        args = ["--dlq", dlq, "--batch-rows", "7000"]
        p = ship(f, "--workers", *mode, "--checkpoint", ckpt, *args) if mode else ship("-", *args, stdin=data)
        got = (p.returncode, p.stderr.replace(dlq.encode(), b"DLQ"), report(p), rejected(dlq), count(), count("uniqExact(Body)"))
        assert got[4] == 60002 and got[2]["malformed"] == 4, (name, got[0], got[1], got[2], got[4])
        base = base or got
        assert b"broken \xff" in got[3] and b"abc123def" not in got[3]
        assert got == base, (name, got[:3], base[:3])
        if mode:
            # "last broken" may still be growing, so the next run reads it again.
            assert json.load(open(ckpt))["entries"][0]["offset"] == len(data) - len(b"last broken")

    # A line far larger than any buffer is never held in memory.
    huge = path("huge.ndjson")
    with open(huge, "wb") as h:
        for _ in range(300):
            h.write(b"h" * MIB)
        h.write(b"\n" + msgs(0, 1000).encode())
    for workers in ("1", "2"):
        reset()
        p = subprocess.Popen([CHVEIN, "ship", huge, "--workers", workers, *DEST], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        with p.stdout, p.stderr:
            out = p.stdout.read()
            _, status, usage = os.wait4(p.pid, 0)
            p.returncode = os.waitstatus_to_exitcode(status)
        assert p.returncode == 0 and b"malformed=1 " in out and count() == 1000, out
        peak = usage.ru_maxrss // (1024 if sys.platform != "darwin" else MIB)
        assert peak < 200, f"{peak} MiB with {workers} workers"

    reset()
    log = write("tail-long.ndjson", msgs(0, 10).encode() + long + b"\n" + msgs(10, 20).encode())
    with Serve("--tail", log) as s:
        wait_for("rows around an over-long line", lambda: count() == 20)
        s.stop()
    print("[PASS] parity: serial, parallel and stdin agree on CRLF, blank, malformed and over-long lines")


class FakeClickHouse(http.server.BaseHTTPRequestHandler):
    on_insert = staticmethod(lambda n: 200)
    error = b""
    inserts = 0

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        type(self).inserts += 1
        status = self.on_insert(self.inserts)
        body = b"" if status == 200 else self.error
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def fake_clickhouse(on_insert, error=b""):
    handler = type("Handler", (FakeClickHouse,), {"on_insert": staticmethod(on_insert), "inserts": 0, "error": error})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, ["--endpoint", f"http://127.0.0.1:{server.server_port}"]


def test_failures_match():
    blocked = write("not-a-dir", "x")
    quick = write("quick.toml", "[retry]\nmax_retries = 1\n")
    good = write("good.ndjson", msgs(0, 5000))
    big = msgs(0, 80000, "x" * 450)
    for workers in ("1", "3"):
        ckpt = path(f"fail-{workers}.ckpt")
        args = ["--workers", workers, "--checkpoint", ckpt, "--batch-rows", "2000", "--config", quick]
        # A rejected batch that cannot be saved to the DLQ is a failure, not a success.
        server, dest = fake_clickhouse(lambda n: 400)
        p = ship(good, *args, "--dlq", blocked, dest=dest)
        server.shutdown()
        assert p.returncode != 0 and not os.path.exists(ckpt), (workers, p)
        # The same without a checkpoint, for a missing table: exit 1, not a silent loss.
        server, dest = fake_clickhouse(lambda n: 404, b"Code: 60. DB::Exception: Table t does not exist. (UNKNOWN_TABLE)")
        p = ship(good, "--workers", workers, "--dlq", blocked, dest=dest)
        assert p.returncode == 1 and p.stderr, (workers, p)
        p = ship(good, "--workers", workers, dest=dest)
        server.shutdown()
        assert p.returncode == 1 and report(p)["failed"] >= 1, (workers, p)
        # The file shrinks while it is read.
        victim = write("victim.ndjson", big)

        def shrink(n):
            if n == 1:
                os.truncate(victim, 1000)
            return 200
        server, dest = fake_clickhouse(shrink)
        p = ship(victim, *args, dest=dest)
        server.shutdown()
        assert p.returncode != 0, (workers, p)
    print("[PASS] failures: unwritable DLQ and a file truncated mid-run fail in both modes")


def test_signals():
    # A quiet pipe flushes on its timer and stops at once, keeping what it had read.
    for extra in ([], ["--flush-ms", "0"]):
        reset()
        p = subprocess.Popen([CHVEIN, "ship", "-", "--batch-rows", "1000000", *extra, *DEST],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        p.stdin.write(msgs(0, 3).encode())
        p.stdin.flush()
        if not extra:
            time.sleep(0.3)
            p.stdin.write(msgs(3, 5).encode())
            p.stdin.flush()
            wait_for("timer flush of idle stdin", lambda: count() == 5, 5)
        time.sleep(0.2)
        t0 = time.time()
        p.send_signal(signal.SIGTERM)
        assert p.wait(timeout=5) == 0, p.stderr.read()
        assert time.time() - t0 < 2
        assert count() == (3 if extra else 5)
    # Redirected files and /dev/null cannot be polled but still work.
    reset()
    with open(write("redirect.ndjson", msgs(0, 7))) as f:
        assert subprocess.run([CHVEIN, "ship", "-", *DEST], stdin=f, capture_output=True, timeout=10).returncode == 0
    assert subprocess.run([CHVEIN, "ship", "-", *DEST], stdin=subprocess.DEVNULL, capture_output=True, timeout=10).returncode == 0
    assert count() == 7

    # ship FILE stops between batches, checkpoints, and the next run completes the file exactly.
    f = write("stop.ndjson", msgs(0, 200000, "s" * 200))
    for workers in ("1", "3"):
        reset()
        ckpt = path(f"stop-{workers}.ckpt")
        args = [f, "--workers", workers, "--checkpoint", ckpt, "--batch-rows", "2000"]
        p = subprocess.Popen([CHVEIN, "ship", *args, *DEST], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        wait_for("first batch", lambda: count() > 0)
        p.send_signal(signal.SIGTERM)
        out, err = p.communicate(timeout=15)
        first = count()
        assert p.returncode == 0 and 0 < first < 200000, (workers, p.returncode, first, out, err)
        assert ship(*args).returncode == 0
        assert (count(), count("uniqExact(Body)")) == (200000, 200000), (workers, first)
    print("[PASS] signals: idle stdin, redirected stdin, ship serial and parallel")


try:
    ch(f"CREATE DATABASE IF NOT EXISTS {DB}")
    subprocess.run([CHVEIN, "init", *DEST], check=True, capture_output=True)
    started = time.time()
    for test in (test_formats, test_symlinks, test_rotation, test_glob_and_unreadable,
                 test_long_lines_and_parity, test_failures_match, test_signals):
        test()
    print(f"\nALL INPUT TESTS PASSED in {time.time() - started:.0f}s")
finally:
    try:
        ch(f"DROP DATABASE IF EXISTS {DB}")
    except Exception as e:
        print(f"could not drop {DB}: {e}")
    shutil.rmtree(tmp, ignore_errors=True)
