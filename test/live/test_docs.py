#!/usr/bin/env python3
"""Checks what docs/ says against the binary, so that the documentation cannot drift. Needs no ClickHouse.

CHVEIN_BIN  binary to test (default: bin/chvein-generic)
"""
import http.server
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CHVEIN = os.environ.get("CHVEIN_BIN", os.path.join(ROOT, "bin", "chvein-generic"))
ENV = {k: v for k, v in os.environ.items() if not k.startswith("CHVEIN_")}


def doc(name):
    with open(os.path.join(ROOT, "docs", name)) as f:
        return f.read()


def run(*args, stdin=""):
    r = subprocess.run([CHVEIN, *args], env=ENV, input=stdin, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, f"{args}: {r.stderr}"
    return r.stdout


def cells(line):
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line)[1:-1]]


def resolved(*args):
    """check-config output as {"section.key": "value"}."""
    out, section = {}, ""
    for line in run("check-config", *args).splitlines():
        if line.startswith("["):
            section = line.strip("[]")
        elif " = " in line:
            key, value = line.split(" = ", 1)
            out[f"{section}.{key}"] = value
    return out


def same(what, documented, actual):
    missing = {k: v for k, v in actual.items() if k not in documented}
    wrong = {k: (v, actual.get(k, "does not exist")) for k, v in documented.items() if actual.get(k) != v}
    assert not missing and not wrong, f"{what}: not documented: {missing}; documented wrongly (doc, binary): {wrong}"


def test_settings():
    documented, flags, variables = {}, set(), set()
    for section, table in re.findall(r"^### `\[(\w+)\]`\n(.*?)(?=^##)", doc("configuration.md"), re.S | re.M):
        rows = [cells(line) for line in table.splitlines() if line.startswith("|")]
        for row in rows[2:]:
            r = dict(zip(rows[0], row))
            documented[f"{section}.{r['Key'].strip('`')}"] = r["Default"].strip("`")
    text = doc("configuration.md")
    same("configuration.md defaults", documented, resolved())
    flags = set(re.findall(r"`(--[a-z-]+)", text))
    variables = set(re.findall(r"`(CHVEIN_[A-Z_]+)`", text))
    help_text = "".join(run(c, "--help") for c in ("serve", "ship"))
    real_flags = set(re.findall(r"^  (--[a-z-]+)", help_text, re.M))
    real_vars = set(re.findall(r"CHVEIN_[A-Z_]+", help_text))
    assert flags - {"--help"} == real_flags, f"flags differ from --help: {(flags - {'--help'}) ^ real_flags}"
    assert variables == real_vars, f"variables differ from --help: {variables ^ real_vars}"
    print(f"[PASS] configuration.md: {len(documented)} defaults, {len(flags) - 1} flags, {len(variables)} variables")


def test_example_file():
    """Values that differ from the default must say so in a comment."""
    path = os.path.join(ROOT, "deploy", "chvein.toml.example")
    with open(path) as f:
        noted = {line.split("=")[0].strip() for line in f if "default:" in line}
    defaults, example = resolved(), resolved("--config", path)
    changed = {k.split(".")[1] for k in example if example[k] != defaults[k]}
    assert changed == noted, f"chvein.toml.example: changed {changed}, but marked {noted}"
    print("[PASS] chvein.toml.example")


def test_redaction():
    bodies = []

    class ClickHouse(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            bodies.append(self.rfile.read(int(self.headers["Content-Length"])).decode())
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *_):
            pass

    table = re.search(r"^## Before and after\n(.*?)^## ", doc("redaction.md"), re.S | re.M)[1]
    rows = [[c.strip("`") for c in cells(line)] for line in table.splitlines() if line.startswith("| `")]
    assert len(rows) > 10
    with http.server.HTTPServer(("127.0.0.1", 0), ClickHouse) as srv:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        run("ship", "-", "--endpoint", f"http://127.0.0.1:{srv.server_port}", "--format", "json", "--compression", "none",
            stdin="".join(json.dumps({"msg": before}) + "\n" for before, _ in rows))
        srv.shutdown()
    stored = [json.loads(line)["Body"] for line in "".join(bodies).splitlines() if line.startswith("{")]
    assert len(stored) == len(rows), bodies
    for (before, after), got in zip(rows, stored):
        assert got == (before if after == "unchanged" else after), f"{before!r}: documented {after!r}, stored {got!r}"
    print(f"[PASS] redaction.md: {len(rows)} examples")


def test_metrics():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p = subprocess.Popen([CHVEIN, "serve", "--listen", f"127.0.0.1:{port}"], env=ENV, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                text = urllib.request.urlopen(f"http://127.0.0.1:{port}/metrics", timeout=5).read().decode()
                break
            except OSError:
                time.sleep(0.05)
        real = set(re.findall(r"^# TYPE (\w+)", text, re.M))
        table = re.search(r"^## Metrics\n(.*?)^```", doc("operations.md"), re.S | re.M)[1]
        documented = set(re.findall(r"`(chvein_\w+)`", table))
        assert documented == real, f"operations.md metrics: missing {real - documented}, unknown {documented - real}"
    finally:
        p.terminate()
        p.wait()
    print(f"[PASS] operations.md: {len(real)} metrics")


if __name__ == "__main__":
    failed = 0
    for test in (test_settings, test_example_file, test_redaction, test_metrics):
        try:
            test()
        except AssertionError as e:
            failed += 1
            print(f"[FAIL] {test.__name__}: {e}")
    sys.exit(1 if failed else 0)
