# chvein

[![CI](https://github.com/Aryainguz/chvein/actions/workflows/ci.yml/badge.svg)](https://github.com/Aryainguz/chvein/actions/workflows/ci.yml)
[![Pages](https://github.com/Aryainguz/chvein/actions/workflows/pages.yml/badge.svg)](https://aryainguz.github.io/chvein/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

chvein is a small, single-binary log gateway for ClickHouse written in [Blood](https://blood-lang.org) (pre-alpha v0.0.28). It ingests OTLP/HTTP logs (protobuf or JSON) and NDJSON files, filters and redacts sensitive fields, and writes batches directly to ClickHouse using native RowBinary+LZ4 or JSONEachRow+Gzip.

Website & interactive benchmarks: [aryainguz.github.io/chvein](https://aryainguz.github.io/chvein/) · Full benchmark data: [bench/RESULTS.md](bench/RESULTS.md)

## Quickstart

### Prerequisites
- Linux x86_64 (macOS arm64 / Linux arm64 should build with Blood, though CI currently tests Linux x86_64).
- ClickHouse 26.11 or 27.1. CI runs the smoke and end-to-end tests on ClickHouse 26.11; the benchmarks below were run on ClickHouse 27.1. Older versions haven't been tested.
- A running ClickHouse HTTP endpoint on `http://127.0.0.1:8123` (e.g., via `clickhouse server` or Docker: `docker run -d --name ch -p 127.0.0.1:8123:8123 clickhouse/clickhouse-server:26.11-alpine`).
- Either download a pre-built binary from [GitHub Releases](https://github.com/Aryainguz/chvein/releases) or install Blood 0.0.28 to build from source:

```bash
curl -fsSL https://blood-lang.org/install.sh | sh -s -- --version 0.0.28
export PATH="$HOME/.blood/bin:$PATH"
```

### Build, ship logs, and send an OTLP request

```bash
git clone https://github.com/Aryainguz/chvein.git && cd chvein
blood build chvein.main --release --lto=full -o bin/chvein && strip -s bin/chvein

# 1. Create the default 16-column ClickStack / HyperDX otel_logs table
./bin/chvein init --endpoint http://127.0.0.1:8123

# 2. Ship the bundled NDJSON fixture with filtering, redaction, checkpoint, and DLQ
./bin/chvein ship test/fixtures/smoke.ndjson \
  --endpoint http://127.0.0.1:8123 \
  --format rowbinary --compression lz4 \
  --checkpoint /tmp/chvein.ckpt --dlq /tmp/chvein-dlq \
  --min-status 400 --min-latency 500 --min-severity error --match-any

# 3. Start the OTLP/HTTP gateway locally (Ctrl+C or SIGTERM drains buffered rows cleanly)
./bin/chvein serve --listen 127.0.0.1:4318 --endpoint http://127.0.0.1:8123 --flush-ms 200 &
SERVE_PID=$!

# 4. Send a sample OTLP/HTTP JSON log record
curl -fsS http://127.0.0.1:4318/v1/logs \
  -H 'Content-Type: application/json' \
  -d '{"resourceLogs":[{"resource":{"attributes":[{"key":"service.name","value":{"stringValue":"demo-api"}}]},"scopeLogs":[{"logRecords":[{"timeUnixNano":"1767170401000000000","severityNumber":17,"severityText":"ERROR","body":{"stringValue":"checkout failed for alice@example.com api_key=sk_live_12345"}}]}]}]}'

# Stop serve cleanly (drains the in-memory batch to ClickHouse)
kill -TERM $SERVE_PID && wait $SERVE_PID

# 5. Verify rows and redaction in ClickHouse
curl -fsS 'http://127.0.0.1:8123/?query=SELECT+ServiceName,SeverityText,Body+FROM+default.otel_logs+FORMAT+PrettyCompact'
```

## Benchmarks

All numbers below are 3-run medians from synthetic single-host benchmarks against a live local ClickHouse instance on Linux x86_64. Raw CSVs live in `bench/` and are reproduced in [bench/RESULTS.md](bench/RESULTS.md).

![chvein live ClickHouse benchmarks](docs/benchmarks.svg)

### 1M NDJSON logs -> ClickHouse (50k batch, compact 11-column schema, 567,405/1M rows kept)

Like-for-like `JSONEachRow + Gzip` first, followed by chvein's native `RowBinary + LZ4` path:

| Implementation | Wire format | Median | Throughput | CPU | Peak RSS | Binary |
|---|---|---:|---:|---:|---:|---:|
| chvein-native (1 worker) | JSON + Gzip6 | 2,367.7 ms | 422,353 rows/s | 1.39 s | 24.3 MiB | 2.69 MiB* |
| Go 1.27 baseline | JSON + Gzip6 | 3,699.0 ms | 270,342 rows/s | 2.70 s | 59.6 MiB | 9.59 MiB |
| Rust 1.85 baseline | JSON + Gzip6 | 3,705.4 ms | 269,876 rows/s | 2.65 s | 19.1 MiB | 0.68 MiB |
| Vector 0.64.0 (VRL) | JSON + Gzip | 5,415.7 ms | 184,647 rows/s | 10.37 s | 265.0 MiB | 161.7 MiB |
| OTel Collector Contrib 0.167† | Native TCP + LZ4 | 4,962.4 ms | 201,514 rows/s | 12.51 s | 1,159.3 MiB | 390.8 MiB |
| chvein-native (1 worker) | RowBinary + LZ4 | 1,853.7 ms | 539,465 rows/s | 0.71 s | 22.9 MiB | 2.69 MiB* |
| chvein-native (8 workers, 100k) | RowBinary + LZ4 | 691.7 ms | 1,445,812 rows/s | 0.84 s | 142.1 MiB | 2.69 MiB* |

*Stripped binary sizes on x86_64-linux for v0.1.1-alpha: locally built `chvein-native` 2.69 MiB (used for these benchmarks), and portable downloads from [GitHub Releases](https://github.com/Aryainguz/chvein/releases): `chvein-linux-x86_64` 2.92 MiB and `chvein-small-linux-x86_64` 2.22 MiB. The earlier NDJSON matrix CSV recorded 2.07 MiB before `serve` and OTLP protobuf were added.
†OTel Collector Contrib ran without filter/redaction processors in this NDJSON filelog test and therefore inserted all 1,000,000 rows instead of 567,405.

### 1M OTLP/HTTP Protobuf+Gzip -> ClickStack 16-column `otel_logs` (8 keep-alive senders)

| Collector | Wire to ClickHouse | Median | Throughput | CPU | Peak RSS | Binary |
|---|---|---:|---:|---:|---:|---:|
| chvein serve (no-redact) | RowBinary + LZ4 | 696.9 ms | 1,434,914 rows/s | 1.23 s | 190.3 MiB | 2.69 MiB |
| chvein serve (PII redact) | RowBinary + LZ4 | 715.7 ms | 1,397,202 rows/s | 1.57 s | 166.6 MiB | 2.69 MiB |
| OTel Collector Contrib 0.167 | Native TCP + LZ4 | 940.6 ms | 1,063,128 rows/s | 4.76 s | 1,443.7 MiB | 390.8 MiB |

In this OTLP run, chvein uses 3.03× less CPU with redaction enabled (3.87× less without) and 7.6–8.7× less peak RSS than OTel Collector Contrib.

## Commands & Configuration

- `chvein init` — create the `otel_logs` table (ClickStack 16-column schema by default; pass `--schema compact` for the 11-column schema).
- `chvein ship [FILE|-]` — stream NDJSON from a file or stdin into ClickHouse. Supports `--workers N`, `--checkpoint PATH`, `--dlq DIR`, filters, and redaction. Exits nonzero if any batch fails delivery without a DLQ, or if too many input lines are malformed.
- `chvein serve` — long-lived OTLP/HTTP (`/v1/logs`) and file-tailing daemon with `/healthz`, `/readyz`, and Prometheus `/metrics`.
- `chvein otlp <FILE>` — one-shot ingest of an OTLP protobuf or JSON file (gzip auto-detected).
- `chvein dlq-replay <DIR>` — replay `.dlq` batch files (encoded batches that failed delivery) from a DLQ directory back into ClickHouse, removing each file only after ClickHouse accepts it.
- `chvein check-config [--config FILE]` — resolve and validate TOML, environment variables, and CLI flags identically to `serve` (exits 2 on error).
- `chvein bench <FILE>` — run the local pipeline against a no-op sink.

Configuration precedence for `serve` and `check-config`: defaults -> TOML file (`--config` or `CHVEIN_CONFIG`) -> `CHVEIN_*` environment variables -> explicit CLI flags. Both `--flag value` and `--flag=value` forms are supported; unknown flags and invalid enum/numeric values fail fast with exit code 2.

Key environment variables:
`CHVEIN_CLICKHOUSE_ENDPOINT`, `CHVEIN_CLICKHOUSE_DATABASE`, `CHVEIN_CLICKHOUSE_TABLE`, `CHVEIN_CLICKHOUSE_USER`, `CHVEIN_CLICKHOUSE_PASSWORD`, `CHVEIN_CONFIG`, `CHVEIN_LISTEN_HOST`, `CHVEIN_LISTEN_PORT`, `CHVEIN_SCHEMA`, `CHVEIN_FORMAT`, `CHVEIN_COMPRESSION`, `CHVEIN_DLQ_PATH`, `CHVEIN_CHECKPOINT_PATH`, `CHVEIN_WORKERS`.

## NDJSON Input

`chvein ship` and `chvein serve --tail` read one JSON object per line. Blank lines are ignored. Only `msg` is required:

```json
{"msg":"server started"}
{"ts":1767170400000,"level":"error","service":"checkout","status":502,"msg":"payment failed"}
```

| Field | Type | Required | Default when omitted |
|---|---|---|---|
| `msg` | string | yes | — |
| `ts` | integer Unix timestamp (seconds, milliseconds, microseconds, or nanoseconds) | no | Time the line was ingested |
| `level` | string (`trace`, `debug`, `info`, `warn`, `error`, `fatal`, and common aliases) | no | `info` |
| `service` | string | no | empty string |
| `trace_id` | string | no | empty string |
| `status` | integer | no | `0` |
| `latency_ms` | integer | no | `0` |
| `user_email` | string | no | empty string |
| `path` | string | no | empty string |

Unknown fields are ignored. Invalid JSON, a missing `msg`, a field of the wrong type, and `null` in any of these fields make the line malformed. String timestamps are not supported.

Malformed lines are counted in `malformed`. With `--dlq DIR`, they are saved before the checkpoint advances, as unique `malformed-*.rejected` files in that directory. These files contain the original lines with best-effort text redaction applied (invalid UTF-8 bytes are preserved as-is), so keep the directory private. `chvein dlq-replay` leaves these files alone; fix the lines and send the file through `chvein ship` again. Without a DLQ, malformed lines are discarded.

Any malformed input prints a warning to stderr. `chvein ship` exits with code 1 if more than 10% of the lines in a run are malformed, or if every line is malformed. Change the limit with `--max-malformed-percent N` (0–100; 0 fails on any malformed line). The run still delivers valid lines, and the checkpoint advances over delivered and processed lines, including malformed ones, so configure `--dlq` if you need to recover rejected lines.

## Design Decisions

1. **Lock-free ingest shards + pipelined flushers.** `chvein serve` binds `SO_REUSEPORT` listener shards (up to 8). Each shard holds its own compiled filter and redaction policy, so gzip inflation, protobuf/JSON decoding, filtering, redaction, and RowBinary encoding all happen lock-free before acquiring the shared mutex solely to append encoded bytes. Four background flusher workers overlap LZ4/Gzip compression and ClickHouse HTTP POSTs with ingest.
2. **RowBinary + LZ4 over JSON + Gzip.** Encoding directly to ClickHouse's `RowBinary` wire format avoids server-side JSON parsing and cuts CPU roughly in half compared to `JSONEachRow + Gzip6`. Both formats remain supported so you can trade compatibility for speed.
3. **Ordered checkpointing and directory DLQ.** Because four flushers finish out of order, `serve` tracks completed batch sequence numbers and only advances the atomic checkpoint file through the highest contiguous committed sequence. If any batch fails without a DLQ configured, checkpointing halts immediately so rows are never silently skipped. Failed batches with `--dlq <dir>` write unique, non-colliding `.dlq` files inside that directory.
4. **Why Blood?** This project also serves as a real-world systems test of Blood (v0.0.28): algebraic effects/services make the `Sink` interface and `MemFs`/`Clock`/`Signals` test doubles clean without mocking frameworks, and linear types enforce resource cleanup at compile time. The tradeoff is a pre-alpha compiler with a smaller ecosystem than Go or Rust.

## Delivery Semantics, Security & Known Gaps

- **OTLP delivery semantics:** `POST /v1/logs` returns HTTP 200 once records are validated, encoded, and buffered in memory (before the asynchronous ClickHouse insert completes). Graceful `SIGTERM` / `SIGINT` stops accepting new requests, drains the queue, flushes to ClickHouse, persists checkpoints, and exits 0. An abrupt `SIGKILL` or power loss can lose rows that were only in memory. Checkpointed file shipping provides at-least-once delivery across restarts.
- **No ingest authentication:** `chvein serve` does not authenticate incoming OTLP clients. Bind to `127.0.0.1` for local demos, or run it inside a private VPC / behind an authenticating reverse proxy (Nginx, Envoy, Traefik).
- **No native TLS:** ClickHouse endpoints must use `http://`. For ClickHouse Cloud or remote clusters, terminate TLS through a local sidecar proxy (e.g., Envoy, Nginx, or stunnel).
- **Least-privilege ClickHouse user:** In production, create a dedicated insert-only user (`GRANT INSERT ON default.otel_logs TO chvein_writer`), pre-create the table using `schema/clickstack_otel_logs.sql`, and set `create_table = false` in `chvein.toml` (without `--create-table`).
- **Best-effort redaction:** Enabled by default. Single-pass scanning redacts email addresses, `Bearer <token>`, `sk-` and `ghp_` prefixes, and `key=value` patterns for `api_key`, `apikey`, `token`, `access_token`, `password`, `passwd`, and `secret`. Treat it as defense-in-depth, not a formal DLP guarantee.
- **Line size limit:** Individual NDJSON lines over 1 MiB are skipped to bound memory and counted in `malformed` / `chvein_rows_malformed_total`.
- **When not to use chvein:** Use OpenTelemetry Collector or Vector if you need traces/metrics pipelines, non-ClickHouse sinks, native TLS/mTLS, complex VRL/OTTL transformations, or a mature commercial ecosystem.

## Deployment

- **Docker Compose (local demo):** `deploy/docker-compose.yml` binds all ports to `127.0.0.1` and includes ClickHouse, `chvein serve`, and an optional HyperDX profile (`--profile hyperdx`). Note: in HyperDX, you may need to create a log source pointing at `default.otel_logs` on first login.
- **Kubernetes:** `deploy/k8s-daemonset.yaml` defines the `observability` namespace, ConfigMap, and non-root DaemonSet pinned to `ghcr.io/aryainguz/chvein:v0.1.1-alpha` with a 256 MiB memory limit. Create the `chvein-clickhouse-creds` Secret first (instructions are at the top of the file).
- **systemd:** `deploy/chvein.service` runs `chvein serve` with `KillSignal=SIGTERM`.

## Disclaimer & License

chvein is an independent open-source project and is not affiliated with, endorsed by, or sponsored by ClickHouse, Inc. or HyperDX.

Licensed under the [MIT License](LICENSE).
