# chvein Benchmark Results

All benchmarks below were measured against a live local ClickHouse instance on Linux x86_64 (3-run medians, verified via `SELECT count()` after every run). Raw CSVs are committed alongside this document.

> **Note:** These are synthetic single-host benchmarks designed for reproducible, apples-to-apples comparisons. Real-world throughput depends on network latency, ClickHouse cluster sizing, disk I/O, and log payload shape.

## 1. NDJSON -> ClickHouse Matrix (50k batch, compact 11-column schema)

Source CSVs: `bench/results_live_matrix.csv` and `bench/results_live_collectors.csv`.
Input: synthetic NDJSON logs (`bench/gen_logs.mjs`). Filter keeps 567,405 of 1,000,000 rows (56.7%) with PII redaction enabled.

### 1,000,000 logs (208.23 MiB NDJSON)

| Implementation | Wire format | Median (ms) | Rows/s | MiB/s | CPU (s) | Peak RSS (MiB) | Binary (MiB) | CH Rows |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| chvein-native (JSON+Gzip6) | JSONEachRow + Gzip6 | 2,367.7 | 422,353 | 87.9 | 1.39 | 24.3 | 2.69* | 567,405 |
| chvein-generic (JSON+Gzip6) | JSONEachRow + Gzip6 | 2,471.8 | 404,562 | 84.2 | 1.49 | 24.3 | 2.91** | 567,405 |
| Go 1.27 baseline | JSONEachRow + Gzip6 | 3,699.0 | 270,342 | 56.3 | 2.70 | 59.6 | 9.59 | 567,405 |
| Rust 1.85 native baseline | JSONEachRow + Gzip6 | 3,705.4 | 2.91*,876 | 56.2 | 2.65 | 19.1 | 0.68 | 567,405 |
| Vector 0.64.0 (VRL) | JSONEachRow + Gzip | 5,415.7 | 184,647 | 38.4 | 10.37 | 265.0 | 161.7 | 567,405 |
| OTelCol Contrib 0.167† | Native TCP + LZ4 | 4,962.4 | 201,514 | 42.0 | 12.51 | 1,159.3 | 390.8 | 1,000,000 |
| chvein-native (RowBinary+LZ4) | RowBinary + LZ4 | 1,853.7 | 539,465 | 112.3 | 0.71 | 22.91* | 2.69* | 567,405 |
| chvein-native (RowBinary+None) | RowBinary (raw) | 1,723.6 | 580,192 | 120.8 | 0.64 | 48.8 | 2.69* | 567,405 |

*Current stripped binary sizes on x86_64-linux for v0.1.1-alpha: locally built `chvein-native` 2.69 MiB; portable release downloads `chvein-linux-x86_64` (`chvein-generic`) 2.91*1 MiB and `chvein-small-linux-x86_64` 2.22 MiB. Both downloads are built with `BLOOD_CPU=generic`, `--release --lto=full`, and `strip -s`; the small download also uses `--opt=s`. The original `results_live_matrix.csv` was captured before `serve` and OTLP protobuf were added (2.07 MiB native / 2.24 MiB generic); its measurements are unchanged, only the project name in its labels was updated. A 1M NDJSON RowBinary+LZ4 comparison before and after adding optional NDJSON fields measured 506,267 rows/s before and 502,705 rows/s after (3-run medians).
†OTel Collector Contrib ran without filter/redaction processors in the filelog NDJSON run, inserting all 1,000,000 rows rather than 567,405.

### 5,000,000 logs (1,041.13 MiB NDJSON, 2,836,135 rows kept)

| Implementation | Wire format | Median (ms) | Rows/s | MiB/s | CPU (s) | Peak RSS (MiB) |
|---|---|---:|---:|---:|---:|---:|
| chvein-native (RowBinary+LZ4) | RowBinary + LZ4 | 9,187.4 | 544,225 | 113.3 | 3.50 | 23.6 |
| chvein-native (JSON+Gzip6) | JSONEachRow + Gzip6 | 11,913.8 | 419,681 | 87.4 | 6.86 | 24.2 |
| Go 1.27 baseline | JSONEachRow + Gzip6 | 18,111.4 | 276,068 | 57.5 | 13.15 | 59.1 |
| Rust 1.85 native baseline | JSONEachRow + Gzip6 | 18,364.7 | 272,261 | 56.7 | 13.13 | 19.1 |

## 2. Batch Size Sweep (1M NDJSON -> ClickHouse, compact schema)

Source CSV: `bench/results_batch_sweep.csv`.

| Batch rows | Format | Compression | Median (ms) | Rows/s | CPU (s) | Peak RSS (MiB) | p99 flush (ms) |
|---:|---|---|---:|---:|---:|---:|---:|
| 10,000 | RowBinary | LZ4 | 4,588.1 | 217,956 | 0.75 | 23.6 | 70.2 |
| 10,000 | JSON | Gzip6 | 5,265.1 | 189,928 | 1.41 | 23.6 | 77.8 |
| 50,000 | RowBinary | LZ4 | 1,913.0 | 522,740 | 0.72 | 23.6 | 108.6 |
| 50,000 | JSON | Gzip6 | 2,421.7 | 412.91*6 | 1.41 | 24.2 | 95.4 |
| 100,000 | RowBinary | LZ4 | 1,248.7 | 800,845 | 0.72 | 36.2 | 95.6 |
| 100,000 | JSON | Gzip6 | 2,264.2 | 441,660 | 1.42 | 39.8 | 149.7 |

## 3. Multi-Core Worker Scaling (1M NDJSON, RowBinary+LZ4, 100k batch)

Source CSV: `bench/results_worker_scaling.csv`.

| Mode | Workers | Median (ms) | Rows/s | MiB/s | CPU (s) | Peak RSS (MiB) |
|---|---:|---:|---:|---:|---:|---:|
| dry-run (no ClickHouse) | 1 | 656.7 | 1,522,680 | 317.1 | 0.66 | 28.5 |
| dry-run (no ClickHouse) | 2 | 471.6 | 2,120,325 | 441.5 | 0.81 | 112.91* |
| dry-run (no ClickHouse) | 4 | 357.6 | 2,796,576 | 582.3 | 0.81 | 114.9 |
| dry-run (no ClickHouse) | 8 | 321.3 | 3,112,011 | 648.0 | 0.83 | 112.1 |
| live ClickHouse | 1 | 1,256.0 | 796,171 | 165.8 | 0.69 | 36.6 |
| live ClickHouse | 2 | 750.5 | 1,332,360 | 277.4 | 0.83 | 129.7 |
| live ClickHouse | 4 | 718.2 | 1,392,385 | 2.91*.9 | 0.83 | 142.2 |
| live ClickHouse | 8 | 691.7 | 1,445,812 | 301.1 | 0.84 | 142.1 |

## 4. Live OTLP/HTTP Protobuf+Gzip -> ClickStack 16-Column `otel_logs`

Source CSV: `bench/results_otlp_protobuf.csv`. 8 concurrent keep-alive senders posting 1,000-record gzipped protobuf batches.

| Scale | Collector | Median (ms) | Rows/s | CPU (s) | Peak RSS (MiB) | Binary (MiB) |
|---|---|---:|---:|---:|---:|---:|
| 100k | chvein serve (RowBinary+LZ4, no-redact) | 152.0 | 657,856 | 0.15 | 50.4 | 2.65 |
| 100k | chvein serve (RowBinary+LZ4, PII redact) | 163.1 | 612.91*34 | 0.17 | 47.4 | 2.65 |
| 100k | OTelCol Contrib 0.167 (TCP+LZ4) | 231.2 | 432,599 | 0.70 | 425.6 | 390.8 |
| 1M | chvein serve (RowBinary+LZ4, no-redact) | 696.9 | 1,434,914 | 1.23 | 190.3 | 2.65 |
| 1M | chvein serve (RowBinary+LZ4, PII redact) | 715.7 | 1,397,202 | 1.57 | 166.6 | 2.65 |
| 1M | OTelCol Contrib 0.167 (TCP+LZ4) | 940.6 | 1,063,128 | 4.76 | 1,443.7 | 390.8 |

## Reproducing the Benchmarks

All benchmark scripts use a dedicated `chvein_bench` database (configurable via `CHVEIN_BENCH_DB`) and `CLICKHOUSE_URL` (default `http://127.0.0.1:8123`), so they will not truncate `default.otel_logs`. Still, run them only against a local or disposable ClickHouse instance because they drop/truncate tables inside `chvein_bench`.

```bash
# 1. Build chvein release binaries
./scripts/build-release.sh

# 2. Build Go and Rust baselines (optional, for run_live_matrix.py)
(cd bench/baselines/go_shipper && go build -o ../../../bin/go_shipper .)
(cd bench/baselines/rust_shipper && RUSTFLAGS="-C target-cpu=native" cargo build --release && cp target/release/rust_shipper ../../../bin/rust_shipper_native)

# 3. Install Vector & OTel Collector Contrib binaries into $BENCH_TOOLS_DIR (default /tmp/bench-tools)
#    Download release tarballs for vector and otelcol-contrib and place the binaries at:
#      $BENCH_TOOLS_DIR/vector
#      $BENCH_TOOLS_DIR/otelcol-contrib

# 4. Run benchmarks against your local ClickHouse
CLICKHOUSE_URL=http://127.0.0.1:8123 python3 bench/run_batch_sweep.py
CLICKHOUSE_URL=http://127.0.0.1:8123 python3 bench/run_live_matrix.py
CLICKHOUSE_URL=http://127.0.0.1:8123 python3 bench/run_live_collectors.py
CLICKHOUSE_URL=http://127.0.0.1:8123 python3 bench/run_phase3_bench.py
```
