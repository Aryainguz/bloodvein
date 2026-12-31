# Benchmarks

How much CPU and memory does it take to get logs into ClickHouse? These benchmarks run chvein, the OpenTelemetry Collector, Vector, and two small shippers written for this comparison in Go and Rust on the same machine, with the same input, into the same ClickHouse.

## Run them yourself

You need Docker and about 8 GB of memory, nothing else. From a clone of the repository:

```bash
docker compose -f bench/compose.yml run --rm --build quick   # chvein, OTel Collector, Vector
docker compose -f bench/compose.yml run --rm --build full    # three runs of everything
docker compose -f bench/compose.yml down -v                  # clean up
```

The first command compiles chvein from your checkout and downloads the pinned versions of the others, which takes a few minutes the first time. The quick benchmark itself runs for about a minute and ends with a table like the ones below. Every CSV in `bench/results-local/` records the commit, the checksum of the binary, the CPU, the ClickHouse version and the date.

Maintainers can also start the [benchmark workflow](https://github.com/Aryainguz/chvein/actions/workflows/bench.yml) on a public GitHub runner. The tables on this page, the chart in the README and the numbers on the website are generated from `bench/*.csv` by `bench/render.py`, and CI fails if they differ.

## What is measured

**OTLP.** Eight senders post gzipped OTLP/HTTP protobuf requests of 1,000 logs each. The receiver writes them to the 16-column `otel_logs` table. chvein masks secrets, its default; the Collector passes the logs through unchanged. chvein without masking is a separate row.

**NDJSON.** A file of request logs is filtered (`status >= 400`, `latency_ms >= 500` or level `error`, which keeps about 57%), one e-mail field is masked, and the rest is stored. chvein, Vector and the Go and Rust shippers write an 11-column table. The Collector writes the table its exporter creates, with the same values, each stored once: message as body, the other fields as attributes.

- *CPU time* is user plus system time of the process, from start to exit.
- *Peak memory* is the largest resident set.
- *Wall time* runs from the start of the process, or from the first request for OTLP, until `SELECT count()` returns the expected number of rows. A run with a missing or duplicate row fails.
- *Sustained rows/s* is (1M - 100k rows) / (difference of their wall times), or the same with 5M. See the next section.

## Read this before you quote a number

- **Wall time is unfair to Vector and the Collector on files.** They are daemons: their wall time includes startup of the process and a batch timer of up to one second at the end, while `chvein ship` exits when it is done. The sustained rate cancels both. CPU time is the better comparison.
- **The Collector's memory is the peak of a burst.** A million logs arrive as fast as it accepts them, and it runs without `memory_limiter` or `GOMEMLIMIT`. Limiting its memory lowers the peak and costs CPU: with `GOMEMLIMIT=300MiB`, one trial went from 1,339 to 855 MiB and from 3.2 to 9.5 seconds of CPU.
- **chvein pushes back, the Collector buffers.** When its queue is full, chvein answers `429` and the senders retry: 24 times over the three 1M runs with masking, which are 3,000 requests. That is part of why its memory stays low. The Collector accepted everything at once.
- **The Collector can be faster on the clock.** On small or busy machines it sometimes finished the OTLP test first, using more CPU to do so. Quote CPU and memory, not wall time.
- **ClickHouse runs on the same machine** and competes for the same cores. Without a network in between, throughput says little about your setup. CPU per log and memory carry over better.
- **Synthetic logs.** They are short and regular. Long bodies and many attributes shift the balance towards compression.
- **"Go" and "Rust" mean the two small programs in [`bench/baselines`](../bench/baselines/)**, not the languages. The simple versions use what most people would reach for first. The harness also builds tuned versions with faster JSON and gzip libraries. With the same format, gzipped JSON, the tuned versions use 16 to 21% less CPU than chvein on 1M and 5M logs. chvein's default format, RowBinary with LZ4, uses less CPU than either.
- **Different wire formats.** chvein's default for `serve` is RowBinary with LZ4, which is cheaper than the JSON with gzip that the Go, Rust and Vector rows use. Compare those with chvein's JSON row.
- **The tools do more than chvein.** Vector and the Collector are general pipelines with hundreds of components. chvein does one thing.

## Results

<!-- bench:results -->
Measured on 2026-12-31 on INTEL(R) XEON(R) PLATINUM 8573C, 4 vCPU (Debian GNU/Linux 13 (trixie), kernel 7.0.0-1020-azure, x86_64) with ClickHouse 26.11.36.6, median of 3 runs, chvein commit 96403bf1ce5a.

### OTLP/HTTP protobuf + gzip into the 16-column `otel_logs` table

| 100k logs | CPU time | Peak memory | Sustained rows/s | Wall time | Binary |
|---|---:|---:|---:|---:|---:|
| **chvein serve (RowBinary+LZ4, PII redact)** | **0.24 s** | **22 MiB** | – | 235 ms | 3.4 MiB |
| **chvein serve (RowBinary+LZ4, no-redact)** | **0.14 s** | **26 MiB** | – | 217 ms | 3.4 MiB |
| OTel Collector Contrib 0.167.0 (no redaction, TCP+LZ4) | 0.94 s | 430 MiB | – | 364 ms | 390.8 MiB |

| 1M logs | CPU time | Peak memory | Sustained rows/s | Wall time | Binary |
|---|---:|---:|---:|---:|---:|
| **chvein serve (RowBinary+LZ4, PII redact)** | **2.49 s** | **88 MiB** | 303,500 | 3,200 ms | 3.4 MiB |
| **chvein serve (RowBinary+LZ4, no-redact)** | **1.40 s** | **96 MiB** | 285,904 | 3,365 ms | 3.4 MiB |
| OTel Collector Contrib 0.167.0 (no redaction, TCP+LZ4) | 7.52 s | 1,710 MiB | 201,279 | 4,835 ms | 390.8 MiB |

### NDJSON file, filter and redact, into the 11-column compact table

| 100k logs | CPU time | Peak memory | Sustained rows/s | Wall time | Binary |
|---|---:|---:|---:|---:|---:|
| **chvein (RowBinary+LZ4)** | **0.10 s** | **19 MiB** | – | 284 ms | 3.4 MiB |
| **chvein (JSON+Gzip6)** | **0.20 s** | **24 MiB** | – | 350 ms | 3.4 MiB |
| OTel Collector Contrib 0.167.0 (filelog, filter+redact, TCP+LZ4) | 1.67 s | 385 MiB | – | 2,240 ms | 390.8 MiB |
| Vector 0.64.0 (VRL filter+redact, JSON+Gzip) | 1.79 s | 144 MiB | – | 2,101 ms | 161.7 MiB |
| Go simple (encoding/json, compress/gzip) | 0.36 s | 58 MiB | – | 465 ms | 6.5 MiB |
| Go tuned (goccy/go-json, klauspost gzip) | 0.19 s | 56 MiB | – | 277 ms | 8.2 MiB |
| Rust simple (serde_json, flate2 miniz_oxide) | 0.29 s | 18 MiB | – | 403 ms | 0.6 MiB |
| Rust tuned (serde_json, flate2 zlib-rs, reused connection) | 0.15 s | 18 MiB | – | 266 ms | 0.7 MiB |

| 1M logs | CPU time | Peak memory | Sustained rows/s | Wall time | Binary |
|---|---:|---:|---:|---:|---:|
| **chvein (RowBinary+LZ4)** | **0.87 s** | **25 MiB** | 481,798 | 2,152 ms | 3.4 MiB |
| **chvein (JSON+Gzip6)** | **1.90 s** | **26 MiB** | 334,038 | 3,044 ms | 3.4 MiB |
| OTel Collector Contrib 0.167.0 (filelog, filter+redact, TCP+LZ4) | 14.36 s | 496 MiB | 124,218 | 9,485 ms | 390.8 MiB |
| Vector 0.64.0 (VRL filter+redact, JSON+Gzip) | 15.70 s | 150 MiB | 103,386 | 10,806 ms | 161.7 MiB |
| Go simple (encoding/json, compress/gzip) | 3.20 s | 59 MiB | 233,414 | 4,321 ms | 6.5 MiB |
| Go tuned (goccy/go-json, klauspost gzip) | 1.60 s | 61 MiB | 370,477 | 2,706 ms | 8.2 MiB |
| Rust simple (serde_json, flate2 miniz_oxide) | 2.86 s | 20 MiB | 241,915 | 4,123 ms | 0.6 MiB |
| Rust tuned (serde_json, flate2 zlib-rs, reused connection) | 1.54 s | 19 MiB | 365,482 | 2,728 ms | 0.7 MiB |

| 5M logs | CPU time | Peak memory | Sustained rows/s | Wall time | Binary |
|---|---:|---:|---:|---:|---:|
| **chvein (RowBinary+LZ4)** | **4.86 s** | **26 MiB** | 463,199 | 10,863 ms | 3.4 MiB |
| **chvein (JSON+Gzip6)** | **9.22 s** | **26 MiB** | 333,605 | 15,038 ms | 3.4 MiB |
| Go simple (encoding/json, compress/gzip) | 14.95 s | 59 MiB | 245,412 | 20,431 ms | 6.5 MiB |
| Go tuned (goccy/go-json, klauspost gzip) | 7.30 s | 61 MiB | 392,266 | 12,769 ms | 8.2 MiB |
| Rust simple (serde_json, flate2 miniz_oxide) | 14.26 s | 19 MiB | 250,645 | 19,952 ms | 0.6 MiB |
| Rust tuned (serde_json, flate2 zlib-rs, reused connection) | 7.45 s | 20 MiB | 384,993 | 12,994 ms | 0.7 MiB |

### `chvein ship --workers`, 1M NDJSON logs, RowBinary+LZ4

| Target | Workers | Wall time | Rows/s | CPU time | Peak memory |
|---|---:|---:|---:|---:|---:|
| dry run | 1 | 846 ms | 1,181,619 | 0.84 s | 30 MiB |
| dry run | 2 | 871 ms | 1,148,165 | 1.50 s | 119 MiB |
| dry run | 4 | 599 ms | 1,669,275 | 1.59 s | 113 MiB |
| dry run | 8 | 618 ms | 1,619,244 | 1.62 s | 113 MiB |
| ClickHouse | 1 | 1,477 ms | 677,118 | 0.87 s | 39 MiB |
| ClickHouse | 2 | 982 ms | 1,018,679 | 1.45 s | 137 MiB |
| ClickHouse | 4 | 1,007 ms | 992,964 | 1.64 s | 140 MiB |
| ClickHouse | 8 | 1,035 ms | 966,241 | 1.66 s | 140 MiB |

### Batch size, 1M NDJSON logs

| Rows per batch | Format | Wall time | Rows/s | CPU time | Peak memory |
|---:|---|---:|---:|---:|---:|
| 10,000 | rowbinary+lz4 | 4,834 ms | 206,890 | 0.97 s | 13 MiB |
| 10,000 | json+gzip | 5,990 ms | 166,946 | 1.88 s | 12 MiB |
| 50,000 | rowbinary+lz4 | 2,138 ms | 467,626 | 0.89 s | 25 MiB |
| 50,000 | json+gzip | 2,972 ms | 336,443 | 1.83 s | 26 MiB |
| 100,000 | rowbinary+lz4 | 1,466 ms | 682,090 | 0.89 s | 39 MiB |
| 100,000 | json+gzip | 2,736 ms | 365,496 | 1.79 s | 44 MiB |
<!-- /bench:results -->

## Run a single part

Inside the container, or on a Linux host with the tools installed:

```bash
docker compose -f bench/compose.yml run --rm full otlp --runs 5
python3 bench/run.py --help
```

The harness only touches the database `chvein_bench`, which it creates and drops. It refuses to use `default`.

To replace the published numbers, run `python3 bench/run.py --out bench` on a quiet machine, then `python3 bench/render.py`, and commit both.
