#!/usr/bin/env python3
"""Live OTLP ingest tests: the real OpenTelemetry Python SDK and hand-written OTLP/JSON against
`chvein serve` and ClickHouse.

CHVEIN_BIN and CHVEIN_TEST_CH_URL mean the same as in bench/e2e_live_clickhouse.py.
Needs: pip install opentelemetry-sdk opentelemetry-exporter-otlp-proto-http
"""
import base64
import gzip
import json
import os
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import warnings

warnings.filterwarnings("ignore", category=DeprecationWarning)

from opentelemetry._logs import LogRecord, SeverityNumber
from opentelemetry.exporter.otlp.proto.http import Compression
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.resources import Resource
from opentelemetry.trace import NonRecordingSpan, SpanContext, TraceFlags, set_span_in_context

CH_URL = os.environ.get("CHVEIN_TEST_CH_URL", os.environ.get("CLICKHOUSE_URL", "http://127.0.0.1:8123"))
CHVEIN = os.environ.get("CHVEIN_BIN", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "bin", "chvein-native")))
DB = os.environ.get("CHVEIN_E2E_DB", "chvein_live_otlp")
PORT = int(os.environ.get("CHVEIN_E2E_PORT", "14360"))
NOW = time.time_ns()
FORMATS = {"rowbinary": "lz4", "json": "gzip"}


def ch(sql):
    # UTC, whatever the server's timezone.
    url = CH_URL + "/?" + urllib.parse.urlencode({"session_timezone": "UTC"})
    with urllib.request.urlopen(urllib.request.Request(url, data=sql.encode(), method="POST"), timeout=30) as r:
        return r.read().decode().strip()


def rows(table, order="Timestamp, Body"):
    out = ch(f"SELECT toUnixTimestamp64Nano(Timestamp) AS ns, * EXCEPT Timestamp FROM {DB}.{table} "
             f"ORDER BY {order} FORMAT JSONEachRow SETTINGS output_format_json_quote_64bit_integers = 0")
    return [json.loads(x) for x in out.splitlines()]


def wait_count(table, want, timeout=15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        got = int(ch(f"SELECT count() FROM {DB}.{table}"))
        if got >= want:
            return got
        time.sleep(0.1)
    return got


class Serve:
    next_port = PORT

    def __init__(self, table, fmt, *extra):
        self.port = Serve.next_port
        Serve.next_port += 1
        self.log = open(os.path.join(TMP, f"{table}.log"), "w+")
        self.proc = subprocess.Popen(
            [CHVEIN, "serve", f"--listen=127.0.0.1:{self.port}", f"--endpoint={CH_URL}", f"--database={DB}",
             f"--table={table}", "--create-table", f"--format={fmt}", f"--compression={FORMATS[fmt]}",
             "--flush-ms=100", *extra], stdout=self.log, stderr=self.log)
        for _ in range(100):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{self.port}/healthz", timeout=1).read()
                return
            except OSError:
                time.sleep(0.1)
        raise RuntimeError("serve did not start: " + self.output())

    def output(self):
        self.log.flush()
        self.log.seek(0)
        return self.log.read()

    def post(self, body, headers):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/v1/logs", data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status
        except urllib.error.HTTPError as e:
            e.read()
            return e.code

    def post_json(self, doc):
        return self.post(json.dumps(doc).encode(), {"Content-Type": "application/json"})

    def post_proto(self, body, **headers):
        return self.post(body, {"Content-Type": "application/x-protobuf", **headers})

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGTERM)
            try:
                self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        if exc[0]:
            print(self.output(), file=sys.stderr)


# Minimal protobuf writer for requests the SDK cannot produce.
def varint(v):
    out = bytearray()
    while v > 127:
        out.append(v & 127 | 128)
        v >>= 7
    out.append(v)
    return bytes(out)


def field(num, data):
    data = data.encode() if isinstance(data, str) else data
    return varint(num << 3 | 2) + varint(len(data)) + data


def pb_record(body, ts=None, observed=None):
    out = field(5, field(1, body))
    if ts is not None:
        out += varint(1 << 3 | 1) + struct.pack("<Q", ts)
    if observed is not None:
        out += varint(11 << 3 | 1) + struct.pack("<Q", observed)
    return out


def pb_request(records, resource=b""):
    return field(1, field(1, resource) + field(2, b"".join(field(2, r) for r in records)))


# The same logs, once for the SDK and once as the OTLP/JSON a hand-written client would send.
TRACE_ID, SPAN_ID = 0xAB0102030405060708090A0B0C0D0E0F, 0x0102030405060708
LOGS = [
    dict(ts=NOW, observed=NOW + 5, number=17, text="ERROR", body="payment failed for alice@example.com",
         attributes={"http.response.status_code": 502, "ratio": 0.1, "whole": 2.0, "big": 1e300, "tiny": 1.5e-9,
                     "ok": True, "order.id": "A1", "tags": ["a", "b\"c"], "nums": [1, -2], "esc": "tab\t\x1b[0m\u00e9"},
         event="payment.failed", traced=True),
    dict(ts=NOW + 1, observed=NOW + 6, number=9, text=None, attributes={"min": -2**63, "max": 2**63 - 1},
         body={"event": "login", "password": "hunter2", "n": 1, "x": 2.5, "none": None, "deep": {"l": [True, "bob@example.com"]}}),
    dict(ts=None, observed=NOW + 7, number=None, text="WARN", body=["x", 1, 2.25], attributes={}),
    dict(ts=NOW + 3, observed=NOW + 8, number=None, text=None, body=3.75, attributes={}),
    dict(ts=NOW + 4, observed=NOW + 9, number=13, text="WARN", body=b"\x01\x02\xff", attributes={}),
    dict(ts=NOW + 5, observed=NOW + 9, number=5, text="DEBUG", body=None, attributes={}),
]


def any_value(v):
    if v is None:
        return {}
    if isinstance(v, bool):
        return {"boolValue": v}
    if isinstance(v, int):
        return {"intValue": str(v)}
    if isinstance(v, float):
        return {"doubleValue": v}
    if isinstance(v, bytes):
        return {"bytesValue": base64.b64encode(v).decode()}
    if isinstance(v, str):
        return {"stringValue": v}
    if isinstance(v, dict):
        return {"kvlistValue": {"values": key_values(v)}}
    return {"arrayValue": {"values": [any_value(x) for x in v]}}


def key_values(d):
    return [{"key": k, "value": any_value(v)} for k, v in d.items()]


def json_logs(resource):
    records = []
    for i, log in enumerate(LOGS):
        # 64-bit integers may be strings or numbers.
        num = str if i % 2 == 0 else int
        r = {"observedTimeUnixNano": num(log["observed"]), "body": any_value(log["body"]),
             "attributes": key_values(log["attributes"]), "unknownField": [{"x": 1}]}
        if log["ts"]:
            r["timeUnixNano"] = num(log["ts"])
        if log["number"]:
            r["severityNumber"] = log["number"]
        if log["text"]:
            r["severityText"] = log["text"]
        if log.get("event"):
            r["eventName"] = log["event"]
        if log.get("traced"):
            r.update(traceId=f"{TRACE_ID:032X}", spanId=f"{SPAN_ID:016x}", flags=1)
        records.append(r)
    # Records come before the scope and resource they belong to.
    return {"resourceLogs": [{"scopeLogs": [{
        "logRecords": records,
        "scope": {"name": "checkout", "version": "1.2.3", "attributes": key_values({"scope.key": "sv"})},
        "schemaUrl": "https://example.com/scope"}],
        "resource": {"attributes": key_values(resource)}, "schemaUrl": "https://example.com/resource"}]}


def send_with_sdk(port, compression):
    provider = LoggerProvider(resource=Resource({"service.name": "live-api", "host.cpus": 8, "service.version": "9"},
                                                schema_url="https://example.com/resource"))
    exporter = OTLPLogExporter(endpoint=f"http://127.0.0.1:{port}/v1/logs", compression=compression)
    provider.add_log_record_processor(BatchLogRecordProcessor(exporter))
    logger = provider.get_logger("checkout", "1.2.3", "https://example.com/scope", {"scope.key": "sv"})
    for log in LOGS:
        context = None
        if log.get("traced"):
            span = SpanContext(TRACE_ID, SPAN_ID, is_remote=False, trace_flags=TraceFlags(1))
            context = set_span_in_context(NonRecordingSpan(span))
        logger.emit(LogRecord(
            timestamp=log["ts"], observed_timestamp=log["observed"], context=context, severity_text=log["text"],
            severity_number=SeverityNumber(log["number"]) if log["number"] else None,
            body=log["body"], attributes=log["attributes"], event_name=log.get("event")))
    assert provider.force_flush(), "SDK export failed"
    resource = dict(provider.resource.attributes)
    provider.shutdown()
    return resource


def check_expected(got):
    by_ns = {r["ns"]: r for r in got}
    assert len(by_ns) == len(LOGS), sorted(by_ns)
    first = by_ns[NOW]
    assert first["Body"] == "payment failed for [REDACTED]", first
    assert first["LogAttributes"] == {
        "http.response.status_code": "502", "ratio": "0.1", "whole": "2", "big": "1e+300", "tiny": "1.5e-9",
        "ok": "true", "order.id": "A1", "tags": '["a","b\\"c"]', "nums": "[1,-2]", "esc": "tab\t\x1b[0m\u00e9"}, first
    assert (first["TraceId"], first["SpanId"], first["TraceFlags"]) == (f"{TRACE_ID:032x}", f"{SPAN_ID:016x}", 1), first
    assert (first["ServiceName"], first["EventName"]) == ("live-api", "payment.failed"), first
    assert first["ResourceAttributes"]["host.cpus"] == "8", first
    assert first["ResourceSchemaUrl"] == "https://example.com/resource", first
    assert (first["ScopeName"], first["ScopeVersion"], first["ScopeSchemaUrl"], first["ScopeAttributes"]) == (
        "checkout", "1.2.3", "https://example.com/scope", {"scope.key": "sv"}), first
    second = by_ns[NOW + 1]
    assert json.loads(second["Body"]) == {
        "event": "login", "password": "[REDACTED]", "n": 1, "x": 2.5, "none": None, "deep": {"l": [True, "[REDACTED]"]}}, second
    assert second["LogAttributes"] == {"min": str(-2**63), "max": str(2**63 - 1)}, second
    severities = {ns - NOW: (r["SeverityText"], r["SeverityNumber"], r["Body"]) for ns, r in by_ns.items()}
    assert severities[7] == ("WARN", 13, '["x",1,2.25]'), severities  # observed time, number from text
    assert severities[3] == ("INFO", 9, "3.75"), severities
    assert severities[4] == ("WARN", 13, "AQL/"), severities
    assert severities[5] == ("DEBUG", 5, ""), severities


def test_sdk_and_json_match():
    results = {}
    for fmt in FORMATS:
        with Serve(f"sdk_{fmt}", fmt) as sdk, Serve(f"hand_{fmt}", fmt) as hand:
            resource = send_with_sdk(sdk.port, Compression.Gzip if fmt == "json" else Compression.NoCompression)
            assert hand.post_json(json_logs(resource)) == 200
            wait_count(f"sdk_{fmt}", len(LOGS))
            wait_count(f"hand_{fmt}", len(LOGS))
        for source in ("sdk", "hand"):
            results[source, fmt] = rows(f"{source}_{fmt}")
    check_expected(results["sdk", "rowbinary"])
    for key, got in results.items():
        assert got == results["sdk", "rowbinary"], (key, got)

    # `chvein otlp FILE` uses the same decoder.
    path = os.path.join(TMP, "logs.json")
    with open(path, "w") as f:
        json.dump(json_logs(resource), f)
    ch(f"TRUNCATE TABLE {DB}.hand_json")
    subprocess.run([CHVEIN, "otlp", path, f"--endpoint={CH_URL}", f"--database={DB}", "--table=hand_json"],
                   check=True, capture_output=True, timeout=30)
    assert rows("hand_json") == results["sdk", "rowbinary"]
    print("[PASS] 1. SDK protobuf == OTLP/JSON == `chvein otlp`, in RowBinary and JSONEachRow, with every field")


def test_timestamps_and_poison(fmt):
    table = f"ts_{fmt}"
    i64_max = 2**63 - 1
    # What each (time, observed) is stored as; None means the ingest time.
    cases = [(9_300_000_000, None, 9_300_000_000), (50_000_000_000, None, 50_000_000_000), (1, None, 1),
             (9_300_000_000_000, None, 9_300_000_000_000), (20261231131500, None, 20261231131500),
             (9_300_000_000_000_000, None, 9_300_000_000_000_000), (i64_max, None, i64_max), (NOW, 5, NOW),
             (0, NOW, NOW), (2**63, NOW, NOW), (2**64 - 1, NOW, NOW),
             (0, None, None), (None, None, None), (2**64 - 1, 2**64 - 1, None)]
    with Serve(table, fmt) as srv:
        before = time.time_ns()
        # One batch: a single row ClickHouse refuses would lose all of them.
        records = [pb_record(f"pb{i:02}", t, o) for i, (t, o, _) in enumerate(cases)]
        assert srv.post_proto(pb_request(records)) == 200
        doc = []
        for i, (t, o, _) in enumerate(cases):
            r = {"body": {"stringValue": f"js{i:02}"}}
            r.update({k: str(v) for k, v in (("timeUnixNano", t), ("observedTimeUnixNano", o)) if v is not None})
            doc.append(r)
        assert srv.post_json({"resourceLogs": [{"scopeLogs": [{"logRecords": doc}]}]}) == 200
        # Garbage must not take the process down either.
        for bad in (b"", b"\x0a\xff\xff\xff\xff\xff\xff\xff\xff\xff\x01", b"\xff" * 64, b"{", b"[" * 200000):
            assert srv.post_proto(bad) == 400
            assert srv.post(bad, {"Content-Type": "application/json"}) == 400
        assert wait_count(table, 2 * len(cases)) == 2 * len(cases)
        assert srv.proc.poll() is None, srv.output()
    stored = {r["Body"]: r["ns"] for r in rows(table)}
    for i, (_, _, want) in enumerate(cases):
        for body in (f"pb{i:02}", f"js{i:02}"):
            got = stored[body]
            if want is None:
                assert before - 2 * 10**9 <= got <= time.time_ns(), (body, got)
            else:
                assert got == want, (body, got, want)
    print(f"[PASS] 2. extreme and missing timestamps neither crash serve nor poison the batch ({fmt})")


def test_min_severity_and_headers():
    with Serve("sev", "rowbinary", "--min-severity=error") as srv:
        records = [{"severityText": s, "timeUnixNano": str(NOW), "body": {"stringValue": s}} for s in ("INFO", "ERROR", "FATAL", "debug")]
        doc = json.dumps({"resourceLogs": [{"scopeLogs": [{"logRecords": records}]}]}).encode()
        # An Accept header must not decide how the body is parsed.
        assert srv.post(doc, {"Content-Type": "application/json", "Accept": "application/x-protobuf, */*"}) == 200
        proto = pb_request([field(3, "ERROR") + pb_record("pb-error", NOW), field(3, "INFO") + pb_record("pb-info", NOW)])
        assert srv.post_proto(proto, Accept="application/json") == 200
        assert srv.post(doc, {"Content-Type": "text/plain"}) == 415
        wait_count("sev", 3)
    assert sorted(r["Body"] for r in rows("sev")) == ["ERROR", "FATAL", "pb-error"]
    print("[PASS] 3. --min-severity works from severityText alone; only Content-Type picks the encoding")


def test_amplification_is_capped():
    big = field(1, field(1, "k") + field(2, field(1, "A" * 100_000)))
    body = gzip.compress(pb_request([b""] * 10_000, big))
    with Serve("amp", "rowbinary") as srv:
        assert srv.post_proto(body, **{"Content-Encoding": "gzip"}) == 413
        assert srv.post_proto(pb_request([pb_record("after", NOW)])) == 200
        peak = 0
        if os.path.exists(f"/proc/{srv.proc.pid}/status"):
            with open(f"/proc/{srv.proc.pid}/status") as f:
                peak = next(int(x.split()[1]) // 1024 for x in f if x.startswith("VmHWM"))
            assert peak < 200, f"peak RSS {peak} MiB for a {len(body)}-byte request"
        assert wait_count("amp", 1) == 1
    assert [r["Body"] for r in rows("amp")] == ["after"]
    print(f"[PASS] 4. {len(body)}-byte request that expands to 1 GB of rows gets 413 (peak RSS {peak} MiB)")


TMP = tempfile.mkdtemp(prefix="chvein_live_otlp_")
try:
    ch(f"DROP DATABASE IF EXISTS {DB}")
    ch(f"CREATE DATABASE {DB}")
    test_sdk_and_json_match()
    for wire in FORMATS:
        test_timestamps_and_poison(wire)
    test_min_severity_and_headers()
    test_amplification_is_capped()
    print("\nALL LIVE OTLP TESTS PASSED")
finally:
    try:
        ch(f"DROP DATABASE IF EXISTS {DB}")
    except OSError:
        pass
    shutil.rmtree(TMP, ignore_errors=True)
