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
- **The Collector can be faster on the clock.** On small or busy machines it sometimes finished the OTLP test first, using more CPU to do so. Quote CPU and memory, not wall time.
- **ClickHouse runs on the same machine** and competes for the same cores. Without a network in between, throughput says little about your setup. CPU per log and memory carry over better.
- **Synthetic logs.** They are short and regular. Long bodies and many attributes shift the balance towards compression.
- **"Go" and "Rust" mean the two small programs in [`bench/baselines`](../bench/baselines/)**, not the languages. The simple versions use what most people would reach for first. The harness also builds tuned versions with faster JSON and gzip libraries. They are not in the published tables yet; in our trial run, the tuned Go version used less CPU than chvein when both sent gzipped JSON.
- **Different wire formats.** chvein's default for `serve` is RowBinary with LZ4, which is cheaper than the JSON with gzip that the Go, Rust and Vector rows use. Compare those with chvein's JSON row.
- **The tools do more than chvein.** Vector and the Collector are general pipelines with hundreds of components. chvein does one thing.
- **Small memory values in the first CSVs are too high.** The old harness started programs from Python, and Linux lets a child inherit its parent's peak. Values around 15 MiB were that floor. The current harness avoids it.

## Results

<!-- bench:results -->
Measured on 2026-12-31 on an Intel Xeon (8 vCPU, 15 GiB RAM, Debian 13) with ClickHouse 27.1.1, median of 3 runs. The chvein binaries were development builds made before v0.1.1-alpha (2.6 MiB for OTLP and 2.07 MiB for NDJSON), not the release download, and have not been rerun yet.

### OTLP/HTTP protobuf + gzip into the 16-column `otel_logs` table

| 100k logs | CPU time | Peak memory | Sustained rows/s | Wall time | Binary |
|---|---:|---:|---:|---:|---:|
| **chvein serve (RowBinary+LZ4, PII redact)** | **0.17 s** | **47 MiB** | – | 163 ms | 2.6 MiB |
| **chvein serve (RowBinary+LZ4, no-redact)** | **0.15 s** | **50 MiB** | – | 152 ms | 2.6 MiB |
| OTel Collector Contrib 0.167.0 (otlp->ch TCP+LZ4) | 0.70 s | 426 MiB | – | 231 ms | 390.8 MiB |

| 1M logs | CPU time | Peak memory | Sustained rows/s | Wall time | Binary |
|---|---:|---:|---:|---:|---:|
| **chvein serve (RowBinary+LZ4, PII redact)** | **1.57 s** | **167 MiB** | 1,628,664 | 716 ms | 2.6 MiB |
| **chvein serve (RowBinary+LZ4, no-redact)** | **1.23 s** | **190 MiB** | 1,651,679 | 697 ms | 2.6 MiB |
| OTel Collector Contrib 0.167.0 (otlp->ch TCP+LZ4) | 4.76 s | 1,444 MiB | 1,268,677 | 941 ms | 390.8 MiB |

### NDJSON file, filter and redact, into the 11-column compact table

| 10k logs | CPU time | Peak memory | Sustained rows/s | Wall time | Binary |
|---|---:|---:|---:|---:|---:|
| **chvein-native (RowBinary+LZ4)** | **0.01 s** | **15 MiB** | – | 77 ms | 2.1 MiB |
| **chvein-native (RowBinary+None)** | **0.01 s** | **15 MiB** | – | 68 ms | 2.1 MiB |
| **chvein-native (JSON+Gzip6)** | **0.02 s** | **15 MiB** | – | 79 ms | 2.1 MiB |
| **chvein-generic (JSON+Gzip6)** | **0.02 s** | **15 MiB** | – | 88 ms | 2.2 MiB |
| Go 1.27 (JSON+Gzip6) | 0.04 s | 17 MiB | – | 98 ms | 9.6 MiB |
| Rust 1.85 native (JSON+Gzip6) | 0.03 s | 15 MiB | – | 98 ms | 0.7 MiB |

| 100k logs | CPU time | Peak memory | Sustained rows/s | Wall time | Binary |
|---|---:|---:|---:|---:|---:|
| **chvein-native (RowBinary+LZ4)** | **0.08 s** | **16 MiB** | – | 247 ms | 2.1 MiB |
| **chvein-native (RowBinary+None)** | **0.07 s** | **30 MiB** | – | 228 ms | 2.1 MiB |
| **chvein-native (JSON+Gzip6)** | **0.15 s** | **21 MiB** | – | 248 ms | 2.1 MiB |
| **chvein-generic (JSON+Gzip6)** | **0.16 s** | **21 MiB** | – | 253 ms | 2.2 MiB |
| OTel Collector Contrib 0.167.0 (Go, TCP+LZ4)† | 1.64 s | 656 MiB | – | 1,427 ms | 390.8 MiB |
| Vector 0.64.0 (Rust, VRL+Gzip) | 1.22 s | 191 MiB | – | 1,645 ms | 161.7 MiB |
| Go 1.27 (JSON+Gzip6) | 0.30 s | 50 MiB | – | 390 ms | 9.6 MiB |
| Rust 1.85 native (JSON+Gzip6) | 0.27 s | 18 MiB | – | 381 ms | 0.7 MiB |

| 1M logs | CPU time | Peak memory | Sustained rows/s | Wall time | Binary |
|---|---:|---:|---:|---:|---:|
| **chvein-native (RowBinary+LZ4)** | **0.71 s** | **23 MiB** | 560,224 | 1,854 ms | 2.1 MiB |
| **chvein-native (RowBinary+None)** | **0.64 s** | **49 MiB** | 601,564 | 1,724 ms | 2.1 MiB |
| **chvein-native (JSON+Gzip6)** | **1.39 s** | **24 MiB** | 424,668 | 2,368 ms | 2.1 MiB |
| **chvein-generic (JSON+Gzip6)** | **1.49 s** | **24 MiB** | 405,661 | 2,472 ms | 2.2 MiB |
| OTel Collector Contrib 0.167.0 (Go, TCP+LZ4)† | 12.51 s | 1,159 MiB | 254,546 | 4,962 ms | 390.8 MiB |
| Vector 0.64.0 (Rust, VRL+Gzip) | 10.37 s | 265 MiB | 238,663 | 5,416 ms | 161.7 MiB |
| Go 1.27 (JSON+Gzip6) | 2.70 s | 60 MiB | 271,960 | 3,699 ms | 9.6 MiB |
| Rust 1.85 native (JSON+Gzip6) | 2.65 s | 19 MiB | 270,709 | 3,705 ms | 0.7 MiB |

| 5M logs | CPU time | Peak memory | Sustained rows/s | Wall time | Binary |
|---|---:|---:|---:|---:|---:|
| **chvein-native (RowBinary+LZ4)** | **3.50 s** | **24 MiB** | 548,086 | 9,187 ms | 2.1 MiB |
| **chvein-native (JSON+Gzip6)** | **6.86 s** | **24 MiB** | 420,045 | 11,914 ms | 2.1 MiB |
| Go 1.27 (JSON+Gzip6) | 13.15 s | 59 MiB | 276,497 | 18,111 ms | 9.6 MiB |
| Rust 1.85 native (JSON+Gzip6) | 13.13 s | 19 MiB | 272,465 | 18,365 ms | 0.7 MiB |

† Ran without a filter or redaction in these runs, so it inserted every row, about 1.8 times as many as the others. The current harness gives it the same filter and redaction.

### `chvein ship --workers`, 1M NDJSON logs, RowBinary+LZ4

| Target | Workers | Wall time | Rows/s | CPU time | Peak memory |
|---|---:|---:|---:|---:|---:|
| dry run | 1 | 657 ms | 1,522,680 | 0.66 s | 28 MiB |
| dry run | 2 | 472 ms | 2,120,325 | 0.81 s | 113 MiB |
| dry run | 4 | 358 ms | 2,796,576 | 0.81 s | 115 MiB |
| dry run | 8 | 321 ms | 3,112,011 | 0.83 s | 112 MiB |
| ClickHouse | 1 | 1,256 ms | 796,171 | 0.69 s | 37 MiB |
| ClickHouse | 2 | 750 ms | 1,332,360 | 0.83 s | 130 MiB |
| ClickHouse | 4 | 718 ms | 1,392,385 | 0.83 s | 142 MiB |
| ClickHouse | 8 | 692 ms | 1,445,812 | 0.84 s | 142 MiB |

### Batch size, 1M NDJSON logs

| Rows per batch | Format | Wall time | Rows/s | CPU time | Peak memory |
|---:|---|---:|---:|---:|---:|
| 10,000 | rowbinary+lz4 | 4,588 ms | 217,956 | 0.75 s | 24 MiB |
| 10,000 | json+gzip | 5,265 ms | 189,928 | 1.41 s | 24 MiB |
| 50,000 | rowbinary+lz4 | 1,913 ms | 522,740 | 0.72 s | 24 MiB |
| 50,000 | json+gzip | 2,422 ms | 412,926 | 1.41 s | 24 MiB |
| 100,000 | rowbinary+lz4 | 1,249 ms | 800,845 | 0.72 s | 36 MiB |
| 100,000 | json+gzip | 2,264 ms | 441,660 | 1.42 s | 40 MiB |
<!-- /bench:results -->

## Run a single part

Inside the container, or on a Linux host with the tools installed:

```bash
docker compose -f bench/compose.yml run --rm full otlp --runs 5
python3 bench/run.py --help
```

The harness only touches the database `chvein_bench`, which it creates and drops. It refuses to use `default`.

To replace the published numbers, run `python3 bench/run.py --out bench` on a quiet machine, then `python3 bench/render.py`, and commit both.
