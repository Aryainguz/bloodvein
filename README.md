# chvein

[![CI](https://github.com/Aryainguz/chvein/actions/workflows/ci.yml/badge.svg)](https://github.com/Aryainguz/chvein/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Aryainguz/chvein?include_prereleases)](https://github.com/Aryainguz/chvein/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**What can a pre-alpha language do against the OpenTelemetry Collector?** chvein is a log gateway for ClickHouse written in [Blood](https://blood-lang.org): it receives OpenTelemetry logs or reads log files, masks secrets, filters, and inserts into ClickHouse. One binary of about 3.4 MiB, and benchmarks you can rerun with one command.

[Website](https://aryainguz.github.io/chvein/) · [Documentation](https://aryainguz.github.io/chvein/docs/getting-started/) · [Benchmark method and caveats](docs/benchmarks.md)

<!-- bench:readme -->
![CPU time and peak memory for 1M logs: chvein, OTel Collector, Vector and simple Go and Rust shippers](docs/benchmarks.svg)

Shipping 1M OpenTelemetry logs into ClickHouse **with redaction on**, chvein used **3.0x less CPU** and **8.7x less memory** than the OpenTelemetry Collector, which did not redact.

| 1M OTLP/HTTP logs, 8 senders | CPU time | Peak memory | Sustained rows/s | Wall time | Binary |
|---|---:|---:|---:|---:|---:|
| **chvein serve (RowBinary+LZ4, PII redact)** | **1.57 s** | **167 MiB** | 1,628,664 | 716 ms | 2.6 MiB |
| **chvein serve (RowBinary+LZ4, no-redact)** | **1.23 s** | **190 MiB** | 1,651,679 | 697 ms | 2.6 MiB |
| OTel Collector Contrib 0.167.0 (otlp->ch TCP+LZ4) | 4.76 s | 1,444 MiB | 1,268,677 | 941 ms | 390.8 MiB |

Measured on 2026-12-31 on an Intel Xeon (8 vCPU, 15 GiB RAM, Debian 13) with ClickHouse 27.1.1, median of 3 runs. The chvein binaries were development builds made before v0.1.1-alpha (2.6 MiB for OTLP and 2.07 MiB for NDJSON), not the release download, and have not been rerun yet.
<!-- /bench:readme -->

Go and Rust in the chart are [two small shippers](bench/baselines/) we wrote for comparison, not a verdict on the languages. What the numbers do and do not say is in [the caveats](docs/benchmarks.md#read-this-before-you-quote-a-number).

## Try it

You need Docker. This starts ClickHouse with the HyperDX UI, chvein, and an app that sends OpenTelemetry logs:

```bash
git clone https://github.com/Aryainguz/chvein.git && cd chvein
docker compose -f deploy/docker-compose.yml up
```

Open <http://localhost:8080> and watch the logs come in. The app logs e-mail addresses, tokens and API keys on purpose; they arrive as `[REDACTED]`.

## Rerun the benchmark

```bash
docker compose -f bench/compose.yml run --rm --build quick
```

This compiles chvein from your checkout and compares it with the OpenTelemetry Collector and Vector on your machine. After the first build it takes about a minute. Replace `quick` with `full` for three runs of everything, including the Go and Rust shippers.

## Send your own logs

Install the binary on Linux (x86_64 or arm64), or use the image `ghcr.io/aryainguz/chvein:v0.2.0-alpha`:

```bash
curl -fLo chvein "https://github.com/Aryainguz/chvein/releases/download/v0.2.0-alpha/chvein-linux-$(uname -m)"
chmod +x chvein
```

**From an OpenTelemetry SDK.** Start the gateway, then point your application at it:

```bash
./chvein serve --create-table --endpoint http://127.0.0.1:8123

export OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318
export OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf
```

**From a program's output:**

```bash
my-app 2>&1 | ./chvein ship - --create-table --raw-text
```

**From log files**, following rotation and restarts:

```bash
./chvein serve --tail '/var/log/my-app/*.log' --checkpoint state.json
```

[Getting started](docs/getting-started.md) has checksums, a disposable ClickHouse, and building from source.

## What it reads

| Input | Details |
|---|---|
| OTLP/HTTP | Protobuf and JSON, gzip; logs only |
| JSON lines | pino, bunyan, structlog, zap, logback, nginx JSON and most others, without configuration |
| Container logs | Docker `json-file` and Kubernetes CRI |
| Plain text | with `--raw-text` |

It writes the same 16-column `otel_logs` table as the OpenTelemetry Collector, so HyperDX, Grafana and existing queries keep working. Field mapping is described in [Input formats](docs/formats.md).

## Secrets are masked by default

```text
in:  checkout failed for alice@example.com, Authorization: Bearer abc123xyz
out: checkout failed for [REDACTED], Authorization: Bearer [REDACTED]
```

E-mail addresses, bearer tokens, passwords, API keys and values of attributes such as `db.password` are replaced before a log is queued, sent or written to disk. You can add names, exempt names, change the placeholder, or turn it off with `--no-redact`. It is pattern matching, not a guarantee: [what is masked, and what is not](docs/redaction.md).

## Know the limits

- **Pre-alpha compiler.** Blood is at 0.0.28. chvein has unit, fuzz and live ClickHouse tests, but no known production use. Treat it as an experiment.
- **The queue is in memory.** A `200` means accepted, not stored. chvein retries for as long as ClickHouse is down and answers `429` when the queue is full, but a crash loses what was queued. [Details](docs/delivery.md).
- **No TLS.** Use a proxy; [`deploy/clickhouse-cloud`](deploy/clickhouse-cloud/) has a ready one for ClickHouse Cloud.
- **Logs only, over HTTP only.** No gRPC, traces, metrics, or other destinations. If you need those, use the OpenTelemetry Collector or Vector.
- **Linux only.** Blood 0.0.28 cannot link chvein on macOS (undefined `_inline-asm`). Use Docker there.

## Documentation

| | |
|---|---|
| [Getting started](docs/getting-started.md) | Install, send the first logs |
| [Secrets and personal data](docs/redaction.md) | What is masked, settings, limits |
| [Input formats](docs/formats.md) | Fields, container logs, table layouts |
| [Filtering](docs/filtering.md) | Drop noise before it costs storage |
| [Configuration](docs/configuration.md) | Every key, flag and variable |
| [Delivery and reliability](docs/delivery.md) | Retries, dead letters, checkpoints, what can be lost |
| [Security](docs/security.md) | Listen address, token, TLS, ClickHouse user |
| [Operations](docs/operations.md) | systemd, Kubernetes, metrics, troubleshooting |
| [Benchmarks](docs/benchmarks.md) | Method, all results, caveats |

## Why Blood?

The interesting question was whether a language this young can carry a real systems program. Effects make the ClickHouse client, clock, file system and signals replaceable in tests without mocks. Linear types make the compiler reject a leaked file descriptor. The price is a compiler with rough edges and few libraries: the OTLP decoder in this repository is hand-written.

Contributions are welcome, see [CONTRIBUTING.md](CONTRIBUTING.md). chvein is [MIT licensed](LICENSE) and not affiliated with ClickHouse, Inc. or HyperDX.
