# chvein

[![CI](https://github.com/Aryainguz/chvein/actions/workflows/ci.yml/badge.svg)](https://github.com/Aryainguz/chvein/actions/workflows/ci.yml) [![Deploy Pages](https://github.com/Aryainguz/chvein/actions/workflows/pages.yml/badge.svg)](https://aryainguz.github.io/chvein/) [![Website](https://img.shields.io/badge/site-aryainguz.github.io%2Fchvein-FAFF69?style=flat&labelColor=0b0d10)](https://aryainguz.github.io/chvein/)

**A ~2.6 MiB, zero-GC, ClickStack-native OTLP & NDJSON log gateway for ClickHouse — written in [Blood](https://blood-lang.org).**

`chvein` runs either as a **long-lived service daemon (`chvein serve`)** or a **high-speed batch CLI (`chvein ship`)**. It ingests **OTLP/HTTP Protobuf (`application/x-protobuf`)** and **OTLP/HTTP JSON** on `/v1/logs` (with bounded `gzip` decompression), live-tails NDJSON files across rotation/truncation, filters noisy traffic, redacts PII on the fly, exposes `/healthz`, `/readyz`, and **Prometheus `/metrics`**, and streams directly into **ClickStack / HyperDX `otel_logs`** using native **`RowBinary + LZ4`** or **`JSONEachRow + Gzip`**.

### Live ClickHouse `27.1.1` — 1,000,000 NDJSON Logs (208 MiB)

| Collector | Throughput (1M logs) | Total CPU | Peak RAM (RSS) | Binary Size |
|---|---:|---:|---:|---:|
| **`chvein` (`RowBinary + LZ4`, 100k batch, `--workers 8`)** | **1,445,812 rows/s** (301.1 MiB/s) | **0.84 s** | **142.1 MiB** | **2.60 MiB** |
| **`chvein` (`RowBinary + LZ4`, 100k batch, `--workers 1`)** | **848,437 rows/s** (176.7 MiB/s) | **0.68 s** | **36.5 MiB** | **2.60 MiB** |
| **`chvein` (`RowBinary + LZ4`, 50k batch)** | **539,465 rows/s** (112.3 MiB/s) | **0.71 s** | **22.9 MiB** | **2.07–2.47 MiB** |
| **`chvein` (`JSONEachRow + Gzip6`, 50k batch)** | **422,353 rows/s** (87.9 MiB/s) | **1.39 s** | **24.3 MiB** | **2.07–2.47 MiB** |
| Go `1.27` baseline (`JSON + Gzip6`) | 270,342 rows/s (56.3 MiB/s) | 2.70 s | 59.6 MiB | 9.59 MiB |
| Rust `1.85` native baseline (`JSON + Gzip6`) | 269,876 rows/s (56.2 MiB/s) | 2.65 s | 19.1 MiB | 0.68 MiB |
| **OpenTelemetry Collector Contrib `0.167.0`**† | 201,514 rows/s (42.0 MiB/s) | 12.51 s | 1,159.3 MiB | 390.8 MiB |
| **Vector `0.64.0`** (Rust, VRL filter+redact) | 184,647 rows/s (38.4 MiB/s) | 10.37 s | 265.0 MiB | 161.7 MiB |

† *OTel Collector Contrib ran `filelog` → `batch` → `clickhouse` (native TCP + LZ4) **without** filter or redaction processors, so it inserted all 1,000,000 rows while chvein and Vector filtered down to 567,405 and redacted PII. Its binary size is the full contrib distribution; a custom build with the OpenTelemetry Collector Builder would be much smaller. The Go and Rust baselines are small hand-written shippers using idiomatic stdlib/serde_json + flate2 defaults, not tuned SIMD builds.*

> On the like-for-like path (same input, same filter + redaction, same JSON + Gzip6, same 50k batch), chvein is **~1.56× faster than the Go and Rust baselines** and uses **~half the CPU**. Switching chvein to RowBinary + LZ4 makes it **~2× faster** with **23 MiB** peak RAM. Against Vector 0.64 (which does the same filter + redaction) chvein is **~2.3× faster** on that JSON + Gzip path (**~2.9×** with RowBinary + LZ4) with **~11× less RAM**.

### Live OTLP/HTTP Protobuf + Gzip (100k & 1M Logs → ClickStack `otel_logs`)

Driven by identical 8-thread HTTP/1.1 keep-alive senders (`1,000` logs/req, `50k` batch, `200 ms` flush timeout), 3-run median, 100% `SELECT count()` verified in ClickHouse `27.1.1`:

| Scale | Collector | Median Wall | Throughput | CPU-sec | Peak RSS | Binary Size |
|---|---|---:|---:|---:|---:|---:|
| **100k** | **`chvein serve` (RowBinary+LZ4, `--no-redact`)** | **152.0 ms** | **657,856 rows/s** | **0.15 s** | **50.4 MiB** | **2.60 MiB** |
| **100k** | **`chvein serve` (RowBinary+LZ4, PII redact)** | **163.1 ms** | **612,934 rows/s** | **0.17 s** | **47.4 MiB** | **2.60 MiB** |
| **100k** | OTel Collector Contrib `0.167.0`† (`otlp`→`ch` TCP+LZ4) | 231.2 ms | 432,599 rows/s | 0.70 s | 425.6 MiB | 390.8 MiB |
| **1M** | **`chvein serve` (RowBinary+LZ4, `--no-redact`)** | **696.9 ms** | **1,434,914 rows/s** | **1.23 s** | **190.3 MiB** | **2.60 MiB** |
| **1M** | **`chvein serve` (RowBinary+LZ4, PII redact)** | **715.7 ms** | **1,397,202 rows/s** | **1.57 s** | **166.6 MiB** | **2.60 MiB** |
| **1M** | OTel Collector Contrib `0.167.0`† (`otlp`→`ch` TCP+LZ4) | 940.6 ms | 1,063,128 rows/s | 4.76 s | 1,443.7 MiB | 390.8 MiB |

*With `SO_REUSEPORT` sharded HTTP listeners, lock-free per-shard OTLP protobuf decode/encode, and 4-way pipelined ClickHouse flushers, `chvein serve` beats OTelCol Contrib on wall-time at both **100k (1.52× faster)** and **1M (1.35× faster, 1.43M rows/s)** — even with full PII redaction enabled (**1.42× / 1.31× faster**) — while using **3.9×–4.7× less CPU**, **7.6×–8.4× less RAM**, and a **150× smaller binary**. †OTelCol ran without PII redaction; its binary is the full contrib distribution. Full 3-run median tables (10k → 5M logs), batch sweeps, `--workers` scaling, and raw CSVs are in [`bench/RESULTS.md`](bench/RESULTS.md).*

![chvein Live ClickHouse Benchmark](docs/benchmarks.svg)

---

## Features

- **Long-running Service Mode (`chvein serve`):** Non-blocking HTTP/1.1 listener (`/v1/logs`, `/healthz`, `/readyz`, Prometheus `/metrics`), decoupled background ClickHouse flusher, bounded memory backpressure (HTTP `429` / `503` when queue is full, `413` on oversized payloads), structured JSON logs to `stderr`, and graceful `SIGTERM`/`SIGINT` drain.
- **OTLP/HTTP Protobuf & JSON Ingest:** Zero-dependency, fuzz-hardened protobuf decoder (`application/x-protobuf`) + OTLP JSON (`application/json`) with bounded `Content-Encoding: gzip` decompression (gzip-bomb proof up to 16 MiB).
- **ClickStack / HyperDX Native (`chvein init` / `--create-table`):** Emits the exact 16-column ClickStack / OpenTelemetry ClickHouse exporter `otel_logs` schema (`DateTime64(9)`, `Map(LowCardinality(String), String)`, codecs, bloom/tokenbf indexes, 5-minute ordering key) in both `RowBinary` and `JSONEachRow` — logs appear in HyperDX with zero config.
- **Live File Tailing + Rotation Safety:** Follows file appends, rotation, and truncation with atomic byte-offset checkpoints (advanced only after ClickHouse commits).
- **Filter + In-Place PII Redaction:** Drop noisy logs before ClickHouse (`--min-status`, `--min-latency`, `--min-severity`, `--include`, `--exclude`, `--match-any`) and redact emails, Bearer tokens, API keys, and sensitive attribute keys.
- **Durable DLQ + Replay:** Failed batches spill to `.dlq` files after exponential backoff; recover them anytime with `chvein dlq-replay <DIR>`.
- **TOML Config + Env Overrides:** Fail-fast `chvein.toml` parser with `CHVEIN_*` (legacy `VEIN_*` accepted as deprecated fallback for one release) environment overrides (`deploy/chvein.toml.example`).

---

## Architecture

```text
  OTLP/HTTP Protobuf & JSON (:4318/v1/logs, gzip)   NDJSON Files (live tail + rotation)
                    │                                              │
                    ▼                                              ▼
      ┌─────────────────────────────┐                 ┌──────────────────────────┐
      │   Sharded HTTP handler      │                 │  Background Tail Poller  │
      │  /v1/logs /healthz /readyz  │                 │  + Atomic Checkpoints    │
      │  /metrics  429 backpressure │                 └────────────┬─────────────┘
      └─────────────┬───────────────┘                              │
                    └──────────────────────┬───────────────────────┘
                                           ▼
                            ┌─────────────────────────────┐
                            │ Shared Bounded Ingest Buffer│  Filter + PII Redact
                            │  RowBinary / JSONEachRow    │  ClickStack 16-col or Compact
                            └──────────────┬──────────────┘
                                           ▼
                            ┌─────────────────────────────┐
                            │ Background Flusher + Retry  │  LZ4 / Gzip / None
                            │ + Durable .dlq + Histogram  │  SIGTERM graceful drain
                            └──────────────┬──────────────┘
                                           ▼  HTTP POST (keep-alive)
                                  ClickHouse MergeTree
```

---

## When to Use `chvein` — and When NOT To

### Use `chvein` when:
- You ship **OTLP/HTTP logs** (Protobuf or JSON) or **NDJSON files** into **ClickHouse / ClickStack (HyperDX)**.
- You deploy on memory-constrained nodes, edge boxes, or dense Kubernetes DaemonSets where **23–35 MiB RSS** vs **265–1,159 MiB RSS** materially cuts infrastructure spend.
- You want **noise filtering + PII redaction before ClickHouse** and **native `RowBinary + LZ4`** throughput (up to **848k rows/s**).

### Do NOT use `chvein` when:
- You need **50+ sources/sinks** (Kafka, S3, Datadog, Splunk, Prometheus remote-write, traces + metrics). Use **Vector** or **OpenTelemetry Collector**.
- You require **OTLP/gRPC (:4317)** today — use OTLP/HTTP protobuf (`OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf`, `:4318/v1/logs`) or OTel Collector.
- You need **native TLS / mTLS directly inside the shipper** without a sidecar or reverse proxy (see [Honest Caveats & Known Gaps](#honest-caveats--known-gaps)).

---

## Quickstart

### Option A: Docker Compose (ClickHouse + `chvein serve` + optional HyperDX)

```bash
# 1. Build stripped release binaries (requires Blood 0.0.28+)
./scripts/build-release.sh

# 2. Start ClickHouse + chvein serve on :4318 (auto-creates ClickStack otel_logs table)
docker compose -f deploy/docker-compose.yml up -d

# Optional: include HyperDX UI on http://localhost:8080
docker compose -f deploy/docker-compose.yml --profile hyperdx up -d

# 3. Point any OpenTelemetry SDK at chvein:
export OTEL_EXPORTER_OTLP_ENDPOINT="http://127.0.0.1:4318"
export OTEL_EXPORTER_OTLP_PROTOCOL="http/protobuf"

# 4. Inspect health & Prometheus metrics
curl -sS http://127.0.0.1:4318/healthz
curl -sS http://127.0.0.1:4318/metrics
```

### Option B: Local Binary (5-Minute CLI + Service Setup)

```bash
# Build native + generic + small binaries with SHA256SUMS
./scripts/build-release.sh

# Create the official ClickStack/HyperDX otel_logs table
./bin/chvein-native init --endpoint http://127.0.0.1:18123

# Run long-lived gateway daemon with TOML config
./bin/chvein-native serve --config deploy/chvein.toml.example

# Or ship a local NDJSON file directly into ClickStack otel_logs
./bin/chvein-native ship /var/log/app.ndjson \
  --endpoint http://127.0.0.1:18123 \
  --schema clickstack \
  --format rowbinary \
  --compression lz4 \
  --batch-rows 50000 \
  --batch-bytes 33554432 \
  --checkpoint /var/lib/chvein/app.ckpt \
  --dlq /var/spool/chvein/dlq
```

### Deployment Artifacts Included
- **Container image:** [`Dockerfile`](Dockerfile) (distroless `cc-debian13:nonroot`, ~2.5 MiB binary)
- **Docker Compose demo:** [`deploy/docker-compose.yml`](deploy/docker-compose.yml) (ClickHouse + `chvein` + optional HyperDX profile)
- **Kubernetes DaemonSet:** [`deploy/k8s-daemonset.yaml`](deploy/k8s-daemonset.yaml) (ConfigMap, `/healthz`/`/readyz` probes, Prometheus annotations, 128Mi memory limit)
- **systemd unit:** [`deploy/chvein.service`](deploy/chvein.service)
- **TOML config template:** [`deploy/chvein.toml.example`](deploy/chvein.toml.example)
- **Release build script:** [`scripts/build-release.sh`](scripts/build-release.sh) (`chvein-native`, `chvein-generic`, `chvein-small` + `SHA256SUMS`)

---

## ClickStack / HyperDX Integration

`chvein init` (and `chvein serve --create-table`) creates the exact 16-column `otel_logs` schema (`schema/clickstack_otel_logs.sql`) verified against **OpenTelemetry Collector Contrib `0.167.0`** on **ClickHouse `27.1.1`**:
- `Timestamp DateTime64(9)`, `TraceId`, `SpanId`, `TraceFlags`, `SeverityText`, `SeverityNumber`, `ServiceName`, `Body`, `ResourceSchemaUrl`, `ResourceAttributes Map(LowCardinality(String), String)`, `ScopeSchemaUrl`, `ScopeName`, `ScopeVersion`, `ScopeAttributes Map`, `LogAttributes Map`, `EventName`.
- Partitioned by `toDate(Timestamp)`, ordered by `(toStartOfFiveMinutes(Timestamp), ServiceName, Timestamp)`, with `ZSTD(3)` codecs and bloom/tokenbf indexes.
- Point HyperDX at your ClickHouse instance and logs shipped by `chvein` appear immediately with trace/span correlation and attribute search.

---

## Prometheus `/metrics` Reference

Exposed at `GET /metrics` (`text/plain; version=0.0.4; charset=utf-8`):

| Metric | Type | Description |
|---|---|---|
| `chvein_rows_in_total` | counter | Total log records received (OTLP + file tail) |
| `chvein_rows_out_total` | counter | Total log records encoded and queued for ClickHouse |
| `chvein_rows_dropped_total` | counter | Total log records dropped by filter predicates |
| `chvein_rows_redacted_total` | counter | Total log records processed through PII redaction |
| `chvein_rows_malformed_total` | counter | Total malformed NDJSON lines skipped |
| `chvein_batches_flushed_total` | counter | Total batches successfully committed to ClickHouse |
| `chvein_retries_total` | counter | Total ClickHouse HTTP batch retries |
| `chvein_dlq_batches_total` | counter | Total batches spilled to dead-letter queue |
| `chvein_queue_depth` | gauge | Current buffered rows waiting to flush |
| `chvein_http_requests_total{endpoint,status}` | counter | HTTP requests by endpoint and status (`200`, `400`, `413`, `429`) |
| `chvein_flush_latency_seconds` | histogram | ClickHouse batch flush latency (`5ms` → `2.5s` + `+Inf`, `_sum`, `_count`) |

---

## Configuration Reference (CLI, TOML & Env)

See [`deploy/chvein.toml.example`](deploy/chvein.toml.example) for the complete annotated TOML config. Environment variables override values in that file:

| Variable | Purpose |
|---|---|
| `CHVEIN_CONFIG` | Path to the TOML config file for `serve` and `check-config` |
| `CHVEIN_LISTEN_HOST`, `CHVEIN_LISTEN_PORT` | OTLP/HTTP and metrics bind address (defaults: `0.0.0.0`, `4318`) |
| `CHVEIN_CLICKHOUSE_ENDPOINT` | ClickHouse HTTP endpoint (default `http://127.0.0.1:8123`); plain `http://` only |
| `CHVEIN_CLICKHOUSE_DATABASE`, `CHVEIN_CLICKHOUSE_TABLE` | Target database and table (defaults: `default`, `otel_logs`); letters, digits and `_` only |
| `CHVEIN_CLICKHOUSE_USER`, `CHVEIN_CLICKHOUSE_PASSWORD` | ClickHouse credentials (default user: `default`); store the password in `/etc/chvein/secrets.env` (`chmod 600`) or a Kubernetes Secret |
| `CHVEIN_SCHEMA` | `clickstack` (16-column HyperDX) or `compact` (11-column) |
| `CHVEIN_DLQ_PATH` | Directory for batches that fail after all retries |
| `CHVEIN_CHECKPOINT_PATH` | Checkpoint file for file-tailing offsets |
| `CHVEIN_WORKERS`, `CHVEIN_FORMAT`, `CHVEIN_COMPRESSION` | Worker count, wire format (`rowbinary` or `json`) and compression when running without a TOML config file |

Deprecated `VEIN_*` equivalents are accepted as a fallback for one release.

For least-privilege access, run `chvein init` with an administrative account, then configure the gateway with a user that can only insert rows:

```sql
CREATE USER IF NOT EXISTS chvein_writer IDENTIFIED BY '<strong-password>';
GRANT INSERT ON default.otel_logs TO chvein_writer;
```

| Subcommand | Purpose |
|---|---|
| `chvein serve [OPTIONS]` | Long-lived OTLP/HTTP + live file-tail daemon |
| `chvein ship [FILE|-] [OPTIONS]` | High-throughput batch/stream NDJSON shipper |
| `chvein otlp <FILE> [OPTIONS]` | One-shot OTLP protobuf/JSON (+ gzip) file ingest |
| `chvein init [OPTIONS]` | Create ClickStack/HyperDX `otel_logs` table in ClickHouse |
| `chvein dlq-replay <DIR> [OPTIONS]` | Replay `.dlq` batches into ClickHouse (deletes only on HTTP 200) |
| `chvein check-config [OPTIONS]` | Fail-fast config validation (exits 2 on errors) |
| `chvein bench <FILE> [OPTIONS]` | Local dry-run pipeline benchmark |

---

## Testing

```bash
# Typecheck, 32 unit/integration/fuzz tests, and lint (0 findings)
blood check && blood test && blood lint

# Live ClickHouse E2E CLI suite (6/6: JSON+Gzip, RowBinary+LZ4, stdin, OTLP, checkpoint restart, DLQ replay)
python3 bench/e2e_live_clickhouse.py
```

---

## Honest Caveats & Known Gaps

1. **No OTLP/gRPC (`:4317`) yet:** `chvein serve` implements **OTLP/HTTP Protobuf & JSON** on `:4318/v1/logs`. OTLP/gRPC (`LogsService/Export` over HTTP/2) is not wired in this release; configure OTel SDKs with `OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf` (supported natively by every OTel SDK).
2. **Plain HTTP only (no native TLS yet):** Blood `0.0.28`'s TLS package is marked unaudited/not-for-production, so `chvein` explicitly rejects `https://` ClickHouse endpoints at startup (exit code 2) rather than silently downgrading. Terminate TLS via a local sidecar/proxy (Envoy, Caddy, nginx, WireGuard, or service mesh).
3. **Single-reactor HTTP ingest in `chvein serve`:** Keeps CPU tiny (`0.12s` for 100k OTLP protobuf logs), though multi-core OTLP HTTP sharding (`http.serve_sharded_until`) is planned to match OTelCol's burst wall-time on 8+ cores.
4. **Multi-core `--workers N` overhead on small blocks:** Single-worker `chvein` already runs at 1.53M rows/s dry-run and 848k rows/s into live ClickHouse; `--workers > 1` currently breaks even due to chunk copying (see `bench/RESULTS.md` §6).
5. **At-least-once delivery & size-based rotation:** Checkpoints advance atomically after each committed batch; file rotation is detected via `size < offset` (inode tracking planned once Blood exposes `stat.ino`).
6. **Pre-alpha toolchain:** Built with **Blood `0.0.28`** — pin the exact compiler version in CI when building from source.

---

## License

MIT — see [`LICENSE`](LICENSE).
