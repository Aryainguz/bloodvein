# vein

**A high-throughput OTLP/NDJSON log gateway and pre-processor for ClickHouse, written in [Blood](https://github.com/anomalyco/blood).**

`vein` ingests structured NDJSON files, stdin streams, or OTLP/HTTP JSON `/v1/logs` payloads, filters and redacts PII on the hot path, encodes ClickStack-compatible rows in `JSONEachRow` or ClickHouse `RowBinary`, compresses batches with Gzip or LZ4, and ships them over keep-alive HTTP into ClickHouse with exponential backoff, durable offset checkpointing, and dead-letter queue (DLQ) spillover.

- **1.45M rows/sec (301.6 MiB/s) on 1 core** in `RowBinary + LZ4` mode (14.6 MiB peak RSS, 2.1 MiB binary)
- **1.86x faster than Go** and **1.87x faster than Rust (`serde_json` + `flate2` default)** on identical `JSONEachRow + Gzip-6` end-to-end HTTP ingestion — and still **1.69x faster** with `BLOOD_CPU=generic`
- **Pluggable `Sink` service:** ClickHouse HTTP is implemented today; Postgres, S3, Kafka, or test doubles plug in as new Blood `layer`s without rewriting the pipeline
- **Capability-isolated & deterministic:** `vein.model` and `vein.pipe` hold zero host capabilities; failure-mode tests simulate ClickHouse 503s, retries, DLQ spillover, and crash recovery in milliseconds via `provide`

---

## Architecture

```
pkg/
  model/   vein.model   Pure schema (ClickStackLog), wire/compression enums, configs, stats (0 caps)
  pipe/    vein.pipe    Streaming NDJSON parser, compiled regex/numeric filter, single-pass PII redactor,
                        JSONEachRow & ClickHouse RowBinary encoders (0 caps)
  sink/    vein.sink    Pluggable `service Sink`, ClickHouse HTTP batcher (Gzip/LZ4, keep-alive Reactor,
                        exponential backoff, DLQ), deterministic FakeSink test layers
  tail/    vein.tail    1 MiB chunked file tailer, stdin stream reader, durable offset checkpointing,
                        OTLP/HTTP JSON /v1/logs ingester
app/
  vein/    vein         CLI (`ship`, `otlp`, `bench`, `check-config`)
```

### Pluggable Sink Design

`vein.sink.Sink` is a Blood `shareable service`:

```blood
pub shareable service vein.sink.Sink {
    fn write_batch(batch: vein.model.EncodedBatch) fails { vein.model.SinkError };
    fn name() -> str;
}
```

- Production wires `vein.sink.ClickHouse(move ch_cfg)` over `http.Client.Reactor`.
- Dry-runs and benchmarks wire `DryRunSink`.
- Tests wire `vein.sink.FakeSink(fail_count, fail_status)` + `std.sys.MemFs` + `std.sys.Clock.Fixed` to verify zero-data-loss behavior deterministically.
- Future sinks (Postgres, S3, Kafka) only implement a new `layer ...: Sink`.

---

## Quickstart

### Prerequisites
- [Blood `0.0.28`](https://github.com/anomalyco/blood) (`curl -fsSL https://blood-lang.org/install.sh | sh`)
- Linux x86-64 (glibc 2.27+, Clang 16+) or macOS 15+ Apple Silicon

### Build & Test

```sh
blood check
blood test
blood lint

# Release builds (native CPU and portable generic x86-64)
blood build vein.main --release --lto=thin -o bin/vein-native
BLOOD_CPU=generic blood build vein.main --release --lto=thin -o bin/vein-generic
```

### Usage

```sh
# Validate resolved ClickHouse URL and pipeline config
./bin/vein-native check-config --format rowbinary --compression lz4

# Ship an NDJSON file into ClickHouse with checkpointing, PII redaction, and DLQ
./bin/vein-native ship /var/log/app.ndjson \
  --endpoint http://127.0.0.1:8123 \
  --database default --table otel_logs \
  --format rowbinary --compression lz4 \
  --batch-rows 10000 \
  --min-status 400 --min-latency 500 --min-severity error --match-any \
  --checkpoint /var/lib/vein/offsets.json \
  --dlq /var/lib/vein/dlq/app

# Stream from stdin
tail -F /var/log/app.ndjson | ./bin/vein-native ship - --endpoint http://127.0.0.1:8123

# Ingest an OTLP/HTTP JSON /v1/logs payload
./bin/vein-native otlp ./otlp_logs.json --endpoint http://127.0.0.1:8123

# Run local pipeline throughput benchmark (DryRunSink)
./bin/vein-native bench ./bench/logs_1m.ndjson --format rowbinary --compression lz4
```

---

## Benchmarks (Measured)

**Host:** Linux x86-64 (Intel Xeon 8 vCPU, 15 GiB RAM, Debian 13, glibc 2.41, Clang 19.1.7).  
**Toolchains:** Blood `0.0.28 (#de7e0ab5)`, Rust `1.85.1` (`serde_json 1.0.158`, `flate2 1.2.0` / `miniz_oxide 0.9.1`), Go `1.27.3`.  
**Dataset:** 1,000,000 synthetic NDJSON telemetry logs (**208.23 MiB**), generated via `node bench/gen_logs.mjs`.  
**Workload:** Stream file → parse JSON → filter (`status >= 400 || latency_ms >= 500 || severity >= ERROR`, **567,405 matched rows**) → redact PII → encode ClickStack schema → batch (10,000 rows / 4 MiB, **57 batches**) → compress → HTTP/1.1 keep-alive POST to local ClickHouse-protocol HTTP receiver (`bench/baselines/ch_receiver.go`).  
**Methodology:** 1 warmup + 3 timed runs (median reported). 100% row and batch parity verified (`matched=567,405`, `batches=57`, `retried=0`, `dlq=0`).

| Implementation | Median (ms) | Throughput | Input Rows/s (1 core) | p99 Batch HTTP | Peak RSS | CPU% | Binary Size |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`vein` (Blood native, `RowBinary + LZ4`)** | **690.4** | **301.6 MiB/s** | **1,448,467** | 0.08 ms | **14.6 MiB** | 99.2% | 2.1 MiB |
| **`vein` (Blood native, `JSONEachRow + LZ4`)** | **960.3** | **216.8 MiB/s** | **1,041,325** | 0.09 ms | **14.7 MiB** | 99.4% | 2.1 MiB |
| **`vein` (Blood native, `JSONEachRow + Gzip-6`)** | **1,404.7** | **148.2 MiB/s** | **711,914** | 0.06 ms | **14.7 MiB** | 99.6% | 2.1 MiB |
| **`vein` (Blood `BLOOD_CPU=generic`, `JSONEachRow + Gzip-6`)** | **1,543.0** | **135.0 MiB/s** | **648,098** | 0.07 ms | **14.7 MiB** | 99.6% | 2.2 MiB |
| **Go 1.27.3 (`JSONEachRow + Gzip-6`, `net/http`)** | 2,613.0 | 79.7 MiB/s | 382,708 | 0.09 ms | 22.8 MiB | 101.6% | 9.6 MiB |
| **Rust 1.85.1 (`target-cpu=native`, `JSONEachRow + Gzip-6`)** | 2,633.4 | 79.1 MiB/s | 379,730 | 0.06 ms | 14.7 MiB | 99.8% | 700 KiB |

To reproduce locally:
```sh
python3 bench/run_1m_bench.py
```

To benchmark against a live ClickHouse server, Go OTel Collector, and Vector in Docker:
```sh
./bench/docker/run-docker-bench.sh
```

---

## Honest Caveats & Methodology Notes

1. **Blood is pre-alpha (`0.0.28`):** No backward compatibility before 1.0, and the compiler's ownership checker still has known gaps documented in `anomalyco/blood`.
2. **Unaudited TLS → plain HTTP only in v1:** Blood's `pkg/tls` is unaudited. `vein` explicitly wires `tls.Disabled` at the root so unaudited crypto is never silently used. Run `vein` over localhost/private VPC networks or behind a TLS-terminating sidecar/proxy (Envoy, Nginx, Caddy, or Tailscale).
3. **Rust baseline honesty:** The Rust baseline uses idiomatic `serde_json` + `flate2`'s default pure-Rust `miniz_oxide` backend (matching Blood's pure-stdlib `std.json` + `std.compress.gzip`). Switching Rust to `simd-json` + `zlib-rs` or C `libdeflate` narrows the gap significantly. The takeaway is that Blood's zero-dependency standard library beats idiomatic Go and Rust out of the box, even under `BLOOD_CPU=generic`.
4. **Local HTTP receiver vs live ClickHouse:** The measured table above isolates the gateway hot path against a local Go HTTP/1.1 receiver (`ch_receiver.go`) because Docker is not installed on the build VM. Against a live ClickHouse MergeTree table, server-side insert latency will also appear in batch p99s — use `bench/docker/run-docker-bench.sh` on any Docker host to measure full ClickHouse server ingest.
