#!/usr/bin/env python3
"""Live checks of configuration, listen hosts, ingest auth and masking, end to end through the binary.

CHVEIN_BIN          binary to test (default: bin/chvein-native)
CHVEIN_TEST_CH_URL  ClickHouse HTTP endpoint (default: http://127.0.0.1:8123)
CHVEIN_CONFIG_DB    database to create and drop (default: chvein_live_config)
"""
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CH_URL = os.environ.get("CHVEIN_TEST_CH_URL", "http://127.0.0.1:8123")
CHVEIN = os.environ.get("CHVEIN_BIN", os.path.join(ROOT, "bin", "chvein-native"))
DB = os.environ.get("CHVEIN_CONFIG_DB", "chvein_live_config")
SECRET = "S3cretPw99"

# Settings of the calling shell must not decide the outcome.
BASE_ENV = {k: v for k, v in os.environ.items() if not k.startswith("CHVEIN_")}


def sql(query):
    with urllib.request.urlopen(urllib.request.Request(CH_URL + "/", data=query.encode()), timeout=30) as r:
        return r.read().decode().strip()


def run(*args, env=None, stdin=""):
    return subprocess.run([CHVEIN, *args], env={**BASE_ENV, **(env or {})}, input=stdin, capture_output=True, text=True, timeout=30)


def resolved(*args, env=None):
    """Parse check-config output into {"section.key": "raw value"}."""
    r = run("check-config", *args, env=env)
    assert r.returncode == 0, r.stderr
    out, section = {}, ""
    for line in r.stdout.splitlines():
        if line.startswith("["):
            section = line.strip("[]")
        elif " = " in line:
            key, value = line.split(" = ", 1)
            out[f"{section}.{key}"] = value
    return out


def expect(got, **want):
    for key, value in want.items():
        key = key.replace("__", ".")
        assert got[key] == value, f"{key}: expected {value}, got {got[key]}"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Serve:
    def __init__(self, tmp, *args, env=None):
        self.port = free_port()
        self.log_path = os.path.join(tmp, f"serve-{self.port}.log")
        self.log_file = open(self.log_path, "w")
        self.proc = subprocess.Popen(
            [CHVEIN, "serve", "--endpoint", CH_URL, "--database", DB, "--flush-ms", "100", *[a.replace("PORT", str(self.port)) for a in args]],
            env={**BASE_ENV, **(env or {})}, stdout=self.log_file, stderr=self.log_file)
        for _ in range(100):
            assert self.proc.poll() is None, self.log()
            try:
                if self.get("/healthz") == 200:
                    return
            except OSError:
                time.sleep(0.05)
        raise AssertionError("serve did not start: " + self.log())

    def log(self):
        with open(self.log_path) as f:
            return f.read()

    def request(self, path, data=None, headers=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def get(self, path):
        return self.request(path)

    def post(self, body, auth=None):
        payload = {"resourceLogs": [{"resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "risk-assessment-service"}}]},
                                     "scopeLogs": [{"logRecords": [{"timeUnixNano": str(time.time_ns()), "severityNumber": 9, "body": {"stringValue": body}}]}]}]}
        headers = {"Content-Type": "application/json"}
        if auth:
            headers["Authorization"] = auth
        return self.request("/v1/logs", json.dumps(payload).encode(), headers)

    def stop(self):
        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGTERM)
            try:
                self.proc.wait(20)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        self.log_file.close()
        return self.log()


def test_defaults():
    expect(resolved(), server__host='"127.0.0.1"', server__port="4318", server__workers="0", batch__format='"rowbinary"',
           batch__compression='"lz4"', batch__max_rows="50000", redact__emails="true", redact__bearer_tokens="true",
           redact__api_keys="true", redact__replacement='"[REDACTED]"', redact__extra_keys="[]", redact__allow_keys="[]")
    serve_help, ship_help = run("serve", "--help").stdout, run("ship", "--help").stdout
    assert "[default: rowbinary; env: CHVEIN_FORMAT]" in serve_help and "[default: 50000]" in serve_help, serve_help
    assert "[default: json; env: CHVEIN_FORMAT]" in ship_help and "[default: 10000]" in ship_help, ship_help
    print("[PASS] 1. serve defaults are rowbinary/lz4/50000 on 127.0.0.1, and --help agrees")


def test_precedence(tmp):
    toml = os.path.join(tmp, "c.toml")
    with open(toml, "w") as f:
        f.write('[server]\nport = 1111\nworkers = 2\n[batch]\nformat = "json"\ncompression = "none"\ngzip_level = 2\n'
                '[filter]\nmin_status = 100\nexclude_pattern = "from-toml"\n[redact]\nextra_keys = ["employee_id"]\n')
    expect(resolved("--config", toml), server__port="1111", server__workers="2", batch__format='"json"', batch__compression='"none"',
           batch__max_rows="50000", filter__exclude_pattern='"from-toml"', redact__extra_keys='["employee_id"]')

    env = {"CHVEIN_CONFIG": toml, "CHVEIN_FORMAT": "rowbinary", "CHVEIN_COMPRESSION": "gzip", "CHVEIN_WORKERS": "3", "CHVEIN_LISTEN_PORT": "2222"}
    expect(resolved(env=env), server__port="2222", server__workers="3", batch__format='"rowbinary"', batch__compression='"gzip"',
           batch__gzip_level="2", filter__min_status="100")

    flags = ["--listen=localhost:3333", "--workers=4", "--format=json", "--compression=lz4", "--gzip-level=9", "--min-status=400",
             "--min-latency=5", "--min-severity=error", "--match-any", "--include=inc", "--exclude=exc", "--no-redact"]
    expect(resolved(*flags, env=env), server__port="3333", server__host='"localhost"', server__workers="4", batch__format='"json"',
           batch__compression='"lz4"', batch__gzip_level="9", filter__min_status="400", filter__min_latency_ms="5",
           filter__min_severity='"error"', filter__match_any="true", filter__include_pattern='"inc"', filter__exclude_pattern='"exc"',
           redact__emails="false", redact__bearer_tokens="false", redact__api_keys="false", redact__extra_keys="[]")
    print("[PASS] 2. precedence is defaults < TOML < environment < flags for every kind of setting")


def test_errors(tmp):
    for host in ["127.0.0.l", "127.1", "::1", "example.com"]:
        for cmd in ["serve", "check-config"]:
            r = run(cmd, f"--listen={host}:4318")
            assert r.returncode == 2 and "cannot listen on" in r.stderr, (cmd, host, r)
            r = run(cmd, env={"CHVEIN_LISTEN_HOST": host})
            assert r.returncode == 2 and "cannot listen on" in r.stderr, (cmd, host, r)
    assert run("check-config", env={"CHVEIN_LISTEN_HOST": "LOCALHOST"}).returncode == 0

    for name, value in [("CHVEIN_WORKERS", "many"), ("CHVEIN_LISTEN_PORT", "99999"), ("CHVEIN_FORMAT", "xml"), ("CHVEIN_AUTH_TOKEN", "")]:
        r = run("serve", env={name: value})
        assert r.returncode == 2 and name in r.stderr, (name, r)
    toml = os.path.join(tmp, "plain.toml")
    with open(toml, "w") as f:
        f.write("[batch]\nmax_rows = 100\n")
    for args in [["serve", "--config", toml, "--exclude", "("], ["ship", "--exclude", "("], ["init", "--format", "json"], ["init", "--dry-run"]]:
        assert run(*args).returncode == 2, args
    print("[PASS] 3. unclear hosts, bad variables, bad regexes and flags of other commands exit 2")


def test_secrets_not_printed(tmp):
    toml = os.path.join(tmp, "secret.toml")
    cases = [f"[clickhouse]\npassword = {SECRET}\n", f'[clickhouse]\npassword = "{SECRET}\n', f"[clickhouse]\npassword: {SECRET}\n",
             f'[clickhouse]\nendpoint = "http://user:{SECRET}@ch:8123"\n', f"[server]\nauth_token = {SECRET}\n",
             f'[clickhouse]\npassword = "{SECRET}"\n[server]\nauth_token = "{SECRET}"\n']
    for text in cases:
        with open(toml, "w") as f:
            f.write(text)
        for cmd in ["check-config", "init"]:
            r = run(cmd, "--config", toml, "--listen=127.0.0.1:1" if cmd == "check-config" else "--endpoint=http://127.0.0.1:1")
            assert SECRET not in r.stdout + r.stderr, (cmd, text, r)
    env = {"CHVEIN_CLICKHOUSE_PASSWORD": SECRET, "CHVEIN_AUTH_TOKEN": SECRET}
    expect(resolved(env=env), clickhouse__password='"********"', server__auth_token='"********"')
    print("[PASS] 4. neither errors nor check-config print passwords, tokens or endpoint credentials")


def test_auth_and_masking(tmp):
    toml = os.path.join(tmp, "auth.toml")
    with open(toml, "w") as f:
        f.write(f'[server]\nauth_token = "{SECRET}"\ncreate_table = true\n[clickhouse]\ntable = "auth_logs"\n[redact]\nextra_keys = ["employee_id"]\nallow_keys = ["csrf_token"]\n')
    s = Serve(tmp, "--config", toml, "--listen=0.0.0.0:PORT")
    try:
        assert s.get("/healthz") == 200 and s.get("/readyz") == 200 and s.get("/metrics") == 200
        for auth in [None, "Bearer wrong", f"Bearer {SECRET}x", f"Basic {SECRET}", SECRET]:
            assert s.post("refused", auth) == 401, auth
        body = 'login {"password":"hunter2"} employee_id=77 csrf_token=ok1 input_tokens=512 postgres://app:pw1@db/x'
        assert s.post(body, f"Bearer {SECRET}") == 200
        assert s.post("second", f"bearer {SECRET}") == 200
    finally:
        log = s.stop()
    rows = json.loads(sql(f"SELECT groupArray(Body) AS b, groupUniqArray(ServiceName) AS s FROM {DB}.auth_logs FORMAT JSONEachRow"))
    want = 'login {"password":"[REDACTED]"} employee_id=[REDACTED] csrf_token=ok1 input_tokens=512 postgres://app:[REDACTED]@db/x'
    assert sorted(rows["b"]) == sorted([want, "second"]), rows
    assert rows["s"] == ["risk-assessment-service"], rows
    assert SECRET not in log and f"listen=0.0.0.0:{s.port}" in log and "ingest_open_to_network" not in log, log

    # The variable wins over the file.
    s = Serve(tmp, "--config", toml, "--listen=127.0.0.1:PORT", env={"CHVEIN_AUTH_TOKEN": "other"})
    try:
        assert s.post("refused", f"Bearer {SECRET}") == 401 and s.post("third", "Bearer other") == 200
    finally:
        s.stop()
    print("[PASS] 5. auth_token: 401 without the right bearer token, 200 with it; health and metrics open; body masked")


def test_open_listener_warns(tmp):
    s = Serve(tmp, "--table=open_logs", "--create-table", "--listen=0.0.0.0:PORT")
    log = s.stop()
    assert "ingest_open_to_network" in log, log
    s = Serve(tmp, "--table=open_logs", "--listen=LOCALHOST:PORT")
    try:
        assert s.post("no token needed") == 200
    finally:
        log = s.stop()
    assert f"listen=127.0.0.1:{s.port}" in log and "ingest_open_to_network" not in log, log
    print("[PASS] 6. an open listener without a token logs a warning; the log shows the address bound")


def test_ndjson_masking(tmp):
    line = {"ts": time.time_ns() // 10**6, "level": "info", "user_email": "a@b.co", "path": "/cb?access_token=abc", "msg": "employee_id=7 AKIAIOSFODNN7EXAMPLE"}
    toml = os.path.join(tmp, "ship.toml")
    with open(toml, "w") as f:
        f.write('[redact]\nextra_keys = ["employee_id"]\nallow_keys = ["user_email"]\n')
    dest = ["--endpoint", CH_URL, "--database", DB, "--table", "ship_logs", "--create-table", "--schema=compact"]
    assert run("ship", "-", *dest, "--config", toml, stdin=json.dumps(line) + "\n").returncode == 0
    row = json.loads(sql(f"SELECT Path, Body, LogAttributes FROM {DB}.ship_logs FORMAT JSONEachRow"))
    assert row == {"Path": "/cb?access_token=[REDACTED]", "Body": "employee_id=[REDACTED] [REDACTED]", "LogAttributes": '{"user_email":"a@b.co"}'}, row
    print("[PASS] 7. [redact] extra_keys and allow_keys apply to NDJSON bodies, paths and attributes")


def main():
    sql(f"DROP DATABASE IF EXISTS {DB}")
    sql(f"CREATE DATABASE {DB}")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            test_defaults()
            test_precedence(tmp)
            test_errors(tmp)
            test_secrets_not_printed(tmp)
            test_auth_and_masking(tmp)
            test_open_listener_warns(tmp)
            test_ndjson_masking(tmp)
    finally:
        sql(f"DROP DATABASE IF EXISTS {DB}")
    print("ALL CONFIG CHECKS PASSED")


if __name__ == "__main__":
    sys.exit(main())
