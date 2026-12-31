# vein

**A 2 MiB, zero-GC, high-throughput OTLP & NDJSON log gateway for ClickHouse — written in [Blood](https://blood-lang.org).**

`vein` tails NDJSON log files (or stdin / OTLP JSON `/v1/logs`), filters noisy traffic, redacts PII fields on the fly, compresses batches with **LZ4** or **Gzip**, and streams directly into ClickHouse `MergeTree` using native **`RowBinary`** or **`JSONEachRow`** over HTTP.

On **1,000,000 NDJSON logs (208 MiB)** into a live **ClickHouse `27.1.1`** server:

| Collector | Throughput (1M logs) | Total CPU | Peak RAM (RSS) | Binary Size |
|---|---:|---:|---:|---:|
| **`vein` (`RowBinary + LZ4`, 100k batch)** | **800,845 rows/s** (166.8 MiB/s) | **0.72 s** | **36.2 MiB** | **2.07 MiB** |
| **`vein` (`RowBinary + LZ4`, 50k batch)** | **539,465 rows/s** (112.3 MiB/s) | **0.71 s** | **22.9 MiB** | **2.07 MiB** |
| **`vein` (`JSONEachRow + Gzip6`, 50k batch)** | **422,353 rows/s** (87.9 MiB/s) | **1.39 s** | **24.3 MiB** | **2.07 MiB** |
| Go `1.27` baseline (`JSON + Gzip6`) | 270,342 rows/s (56.3 MiB/s) | 2.70 s | 59.6 MiB | 9.59 MiB |
| Rust `1.85` native baseline (`JSON + Gzip6`) | 269,876 rows/s (56.2 MiB/s) | 2.65 s | 19.1 MiB | 0.68 MiB |
| **OpenTelemetry Collector Contrib `0.167.0`**† | 201,514 rows/s (42.0 MiB/s) | 12.51 s | 1,159.3 MiB | 390.8 MiB |
| **Vector `0.64.0`** (Rust, VRL filter+redact) | 184,647 rows/s (38.4 MiB/s) | 10.37 s | 265.0 MiB | 161.7 MiB |

† *OTel Collector Contrib ran `filelog` → `batch` → `clickhouse` (native TCP + LZ4) **without** filter or redaction processors, so it inserted all 1,000,000 rows while vein and Vector filtered down to 567,405 and redacted PII. Its binary size is the full contrib distribution; a custom build with the OpenTelemetry Collector Builder would be much smaller. The Go and Rust baselines are small hand-written shippers using idiomatic stdlib/serde_json + flate2 defaults, not tuned SIMD builds.*

> On the like-for-like path (same input, same filter + redaction, same JSON + Gzip6, same 50k batch), vein is **~1.56× faster than the Go and Rust baselines** and uses **~half the CPU**. Switching vein to RowBinary + LZ4 makes it **~2× faster** with **23 MiB** peak RAM. Against Vector 0.64 (which does the same filter + redaction) vein is **~2.3× faster** on that JSON + Gzip path (**~2.9×** with RowBinary + LZ4) with **~11× less RAM**. Full 3-run median tables (10k → 5M logs), batch sweeps, and raw CSVs are in [`bench/RESULTS.md`](bench/RESULTS.md).

![vein Live ClickHouse Benchmark](docs/benchmarks.svg)

---

## Why `vein` Exists

Running a 390 MiB Go-based OpenTelemetry Collector sidecar that spikes to **1.1 GiB RSS** just to ship structured logs into ClickHouse is overkill for focused log pipelines. `vein` does one job — **parse, filter, redact, batch, compress, and ship to ClickHouse** — in a single **2.07 MiB** native binary with **~23 MiB steady RSS** even across 5,000,000-row (1.02 GiB) streams.

---

## Architecture

```text
  NDJSON file / stdin / OTLP /v1/logs JSON
                    │
                    ▼
        ┌───────────────────────┐
        │   vein.tail / parse   │  Bounded 1 MiB line & 16 MiB OTLP guards
        │   + offset checkpoint │  Atomic .tmp -> rename, rotation detection
        └───────────┬───────────┘
                    │
                    ▼
        ┌───────────────────────┐
        │  vein.filter + redact │  Status / latency / severity / regex predicates
        │                       │  In-place PII scrubbing (email, card, ssn, keys)
        └───────────┬───────────┘
                    │
                    ▼
        ┌───────────────────────┐
        │  vein.sink (batcher)  │  RowBinary or JSONEachRow · LZ4 / Gzip / None
        │  + retry + DLQ + p99  │  Exponential backoff, durable .dlq replay,
        └───────────┬───────────┘  per-batch p50/p99/p999 flush latency
                    │
                    ▼  HTTP POST (keep-alive)
             ClickHouse MergeTree
```

---

## When to Use `vein` — and When NOT To

### Use `vein` when:
- You ship high-volume **NDJSON application logs** or **OTLP/HTTP JSON `/v1/logs`** into **ClickHouse**.
- You run on memory-constrained nodes, edge boxes, or dense Kubernetes DaemonSets where **23 MiB RSS** vs **265–1,159 MiB RSS** directly cuts infrastructure cost.
- You want **drop-noise + PII redaction before ClickHouse** so you don't pay storage or MergeTree CPU on 200 OK health checks or raw emails/API keys.
- You want **native `RowBinary + LZ4`** ingestion (up to **800k rows/s** per core) without writing a custom shipper.

### Do NOT use `vein` when:
- You need **50+ inputs/outputs** (Kafka, S3, Datadog, Splunk, Elasticsearch, Prometheus remote-write, traces + metrics). Use **Vector** or **OpenTelemetry Collector**.
- You need **native TLS / mTLS directly in the shipper** without a sidecar or reverse proxy. `vein` currently speaks plain HTTP only (see [Honest Caveats](#honest-caveats--limitations)).
- You need **OTLP gRPC / Protobuf** ingestion today (`vein` currently supports OTLP/HTTP JSON `/v1/logs`).
- You need **exactly-once** delivery semantics across crashes (ClickHouse + offset checkpoints give **at-least-once** delivery; deduplicate with `ReplacingMergeTree` or insert IDs if required).

---

## 5-Minute Quickstart (Local ClickHouse)

### 1. Start ClickHouse & create the schema

```bash
docker run -d --name clickhouse-vein \
  -p 18123:8123 -p 19000:9000 \
  clickhouse/clickhouse-server:latest

curl -sS "http://127.0.0.1:18123/" --data-binary @schema/clickhouse.sql
```

### 2. Build `vein` (requires Blood `0.0.28+`)

```bash
blood build --release --lto=full -o bin/vein
strip -s bin/vein
./bin/vein --help
```

*(For a portable x86-64 binary across mixed CPUs, prefix with `BLOOD_CPU=generic`. For minimum binary size — 1.53 MiB — add `--opt=s`.)*

### 3. Validate config & ship logs

```bash
# Fail-fast config validation (exits 2 on bad endpoint/table/batch bounds)
./bin/vein check-config \
  --endpoint http://127.0.0.1:18123 \
  --database default \
  --table otel_logs

# Generate 100k realistic NDJSON logs and ship with RowBinary + LZ4
python3 bench/gen_logs.py 100000 /tmp/sample.ndjson
./bin/vein ship /tmp/sample.ndjson \
  --endpoint http://127.0.0.1:18123 \
  --format rowbinary \
  --compression lz4 \
  --batch-rows 50000 \
  --min-status 400 --min-latency 500 --min-severity error --match-any \
  --checkpoint /tmp/sample.ckpt \
  --dlq /tmp/vein-dlq

# Verify rows landed in ClickHouse
curl -sS "http://127.0.0.1:18123/?query=SELECT+count()+FROM+default.otel_logs"
```

### 4. Ship from `stdin`, ingest OTLP JSON, or replay DLQ

```bash
# Stream from stdin
tail -F /var/log/app/app.ndjson | ./bin/vein ship - --endpoint http://127.0.0.1:18123

# Ingest an OTLP/HTTP JSON /v1/logs payload
./bin/vein otlp payload.json --endpoint http://127.0.0.1:18123

# Replay dead-lettered batches after ClickHouse recovers (deletes .dlq files only on HTTP 200)
./bin/vein dlq-replay /var/spool/vein/dlq --endpoint http://127.0.0.1:18123
```

---

## Deployment Snippets

### `systemd` Service

```ini
[Unit]
Description=vein ClickHouse log gateway
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=vein
Group=vein
Environment=VEIN_CLICKHOUSE_ENDPOINT=http://127.0.0.1:8123
Environment=VEIN_CLICKHOUSE_DATABASE=default
Environment=VEIN_CLICKHOUSE_TABLE=otel_logs
Environment=VEIN_CLICKHOUSE_USER=default
EnvironmentFile=-/etc/vein/secrets.env
ExecStart=/usr/local/bin/vein ship /var/log/app/events.ndjson \
  --format rowbinary \
  --compression lz4 \
  --batch-rows 50000 \
  --batch-bytes 33554432 \
  --checkpoint /var/lib/vein/events.ckpt \
  --dlq /var/spool/vein/dlq
Restart=always
RestartSec=3s
KillSignal=SIGTERM
TimeoutStopSec=15s
MemoryMax=128M
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
```

### Docker Compose (with local ClickHouse or TLS proxy)

```yaml
services:
  vein:
    image: debian:bookworm-slim
    command:
      - /usr/local/bin/vein
      - ship
      - /logs/app.ndjson
      - --endpoint=http://clickhouse:8123
      - --format=rowbinary
      - --compression=lz4
      - --batch-rows=50000
      - --checkpoint=/state/app.ckpt
      - --dlq=/state/dlq
    environment:
      VEIN_CLICKHOUSE_USER: default
      VEIN_CLICKHOUSE_PASSWORD: "${CLICKHOUSE_PASSWORD}"
    volumes:
      - ./bin/vein:/usr/local/bin/vein:ro
      - /var/log/app:/logs:ro
      - vein-state:/state
    deploy:
      resources:
        limits:
          memory: 128M
    restart: unless-stopped

volumes:
  vein-state:
```

---

## Configuration Reference

| Flag | Env Var | Default | Description |
|---|---|---|---|
| `--endpoint URL` | `VEIN_CLICKHOUSE_ENDPOINT` | `http://127.0.0.1:8123` | ClickHouse HTTP endpoint (`http://` only; validated fail-fast) |
| `--database DB` | `VEIN_CLICKHOUSE_DATABASE` | `default` | Target database (strict SQL identifier validation) |
| `--table TABLE` | `VEIN_CLICKHOUSE_TABLE` | `otel_logs` | Target table (strict SQL identifier validation) |
| `--user USER` | `VEIN_CLICKHOUSE_USER` | `""` | ClickHouse HTTP Basic Auth user |
| `--password PASS` | `VEIN_CLICKHOUSE_PASSWORD` | `""` | ClickHouse HTTP Basic Auth password |
| `--format FMT` | — | `json` | `json` (`JSONEachRow`) or `rowbinary` (`RowBinary`) |
| `--compression ALG` | — | `gzip` | `none`, `gzip` (level 6), or `lz4` |
| `--batch-rows N` | — | `10000` | Max rows per flush (`50000`–`100000` recommended for ClickHouse) |
| `--batch-bytes N` | — | `4194304` | Max uncompressed bytes per flush (use `33554432` for 50k+ rows) |
| `--min-status N` | — | off | Keep rows with HTTP status ≥ `N` |
| `--min-latency N` | — | off | Keep rows with `latency_ms` ≥ `N` |
| `--min-severity LVL` | — | off | Keep rows with severity ≥ `info|warn|error|fatal` |
| `--match-any` | — | off (AND) | Combine active filter predicates with OR |
| `--include REGEX` | — | off | Keep rows matching regex on body/path/service |
| `--exclude REGEX` | — | off | Drop rows matching regex on body/path |
| `--checkpoint PATH` | — | off | Atomic byte-offset checkpoint file for restart safety |
| `--dlq PATH` | — | off | Directory/prefix for dead-lettered batches on sink failure |
| `--no-redact` | — | off | Disable built-in PII redaction |
| `--dry-run` | — | off | Run full parse/filter/redact/compress pipeline without HTTP POST |

---

## Benchmarks Summary

All benchmarks run **3 times** against a live **ClickHouse `27.1.1.2884`** server with 100% row-count verification. See [`bench/RESULTS.md`](bench/RESULTS.md) for the complete 10k / 100k / 1M / 5M tables, batch-size sweep, and raw CSVs.

### Scaling to 5,000,000 Logs (1.02 GiB → 2,836,135 ClickHouse rows)

| Implementation | Median Wall | Throughput | CPU-sec | Peak RSS | p50 / p99 Flush |
|---|---:|---:|---:|---:|---:|
| **`vein-native` (RowBinary+LZ4)** | **9,187.4 ms** | **544,225 rows/s** (113.3 MiB/s) | **3.50 s** | **23.6 MiB** | 99.5 / 106.6 ms |
| **`vein-native` (JSON+Gzip6)** | **11,913.8 ms** | **419,681 rows/s** (87.4 MiB/s) | 6.86 s | 24.2 MiB | 88.8 / 110.3 ms |
| Go `1.27` baseline (JSON+Gzip6) | 18,111.4 ms | 276,068 rows/s (57.5 MiB/s) | 13.15 s | 59.1 MiB | — |
| Rust `1.85` native baseline (JSON+Gzip6) | 18,364.7 ms | 272,261 rows/s (56.7 MiB/s) | 13.13 s | 19.1 MiB | — |

### Binary Size Optimization

| Build Profile | Size | Delta | 1M Dry-Run |
|---|---:|---:|---:|
| `--release --lto=thin` (baseline) | 2.10 MiB (2,198,368 B) | — | 745 ms |
| **`--release --lto=full` + `strip -s`** | **2.07 MiB (2,166,408 B)** | **-1.5%** | **681 ms (-8.6% faster)** |
| `--release --opt=s --lto=full` + `strip -s` | **1.53 MiB (1,604,328 B)** | **-27.0%** | 748 ms |

---

## Testing

```bash
# Typecheck, unit/integration tests (22/22), and lint (0 findings)
blood check && blood test && blood lint

# Live ClickHouse E2E CLI suite (6/6: JSON+Gzip, RowBinary+LZ4, stdin, OTLP, checkpoint restart, DLQ replay)
python3 bench/e2e_live_clickhouse.py
```

---

## Honest Caveats & Limitations

1. **Plain HTTP only (no native TLS yet):** Blood's `0.0.28` HTTP client does not yet expose native TLS/HTTPS. `vein` explicitly rejects `https://` endpoints at startup (exit code 2) rather than silently downgrading. In production over untrusted networks, run `vein` against a local TLS-terminating proxy (e.g. Caddy, Envoy, or nginx) or over a WireGuard/service-mesh tunnel.
2. **At-least-once delivery:** Checkpoints advance atomically after each committed batch. If `vein` is killed with `SIGKILL` after ClickHouse commits a batch but before the checkpoint rename finishes, the last batch may be re-sent on restart. Use `SIGTERM`/`SIGINT` for graceful drain.
3. **File rotation detection:** Rotation is detected when the file shrinks below the saved byte offset (`size < offset`). If a rotated file grows larger than the old offset before `vein` checks it, inode tracking would be needed (planned for a future release once Blood exposes `stat.ino`).
4. **Toolchain maturity:** `vein` is built with **Blood `0.0.28`** (an early-stage systems language). Pin the exact compiler version in CI when building from source.

---

## License

MIT — see [`LICENSE`](LICENSE).
