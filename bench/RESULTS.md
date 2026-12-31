# `vein` Live ClickHouse Benchmark Results

All numbers below are **measured end-to-end against a live ClickHouse `27.1.1.2884` MergeTree server** (`127.0.0.1:18123` HTTP, `127.0.0.1:19000` native TCP) on the same host, with **3 repeated runs per configuration** (median + min/max spread) and **100% row-count verification** via `SELECT count() FROM default.otel_logs` after every run.

![vein Live ClickHouse Benchmark](../docs/benchmarks.svg)

---

## Hardware & Software Environment

| Component | Version / Spec |
|---|---|
| Host CPU | Intel Xeon (8 vCPU, Linux x86-64) |
| Host RAM | 15 GiB |
| OS / libc | Debian 13, glibc 2.41 |
| ClickHouse | `27.1.1.2884` official static binary (`MergeTree` engine) |
| Blood toolchain | `blood 0.0.28 (#de7e0ab5)` |
| Competitors | **Vector `0.64.0`** (Rust, official release), **OpenTelemetry Collector Contrib `0.167.0`** (Go, official release), custom **Go `1.27.3`** baseline, custom **Rust `1.85.1`** native baseline |
| Workload | Synthetic realistic NDJSON API logs (`bench/gen_logs.py`), ~218 B/line, filter predicate `status >= 400 OR latency_ms >= 500 OR severity >= ERROR` (~56.7% pass-through) + 5-field PII redaction (`user_email`, `card_number`, `ssn`, `password`, `api_key`) |

Raw CSV files committed in `bench/`:
- `bench/results_live_matrix.csv` — 10k, 100k, 1M, 5M dataset matrix
- `bench/results_live_collectors.csv` — Vector `0.64.0` & OTel Collector Contrib `0.167.0` (100k & 1M)
- `bench/results_batch_sweep.csv` — Batch-size sweep (10k, 50k, 100k) on 1M logs

---

## 1. Headline Comparison — 1,000,000 Logs (208.23 MiB) into Live ClickHouse

All runs use 50,000-row batches unless noted (`*` = 100,000-row batch).

| Implementation | Wire Format | Median Wall (min / max) | Throughput | Ingestion | CPU-sec | Peak RSS | p50 / p99 Flush | Binary Size | CH Rows Verified |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`vein-native`** (`100k*`) | **RowBinary + LZ4** | **1,248.7 ms** (1,236.9 / 1,308.9) | **800,845 rows/s** | **166.8 MiB/s** | **0.72 s** | 36.2 MiB | 92.3 / 95.6 ms | **2.07 MiB** | 567,405 |
| **`vein-native`** | **RowBinary + None** | **1,723.6 ms** (1,692.8 / 1,742.7) | **580,192 rows/s** | **120.8 MiB/s** | **0.64 s** | 48.8 MiB | 94.2 / 103.2 ms | **2.07 MiB** | 567,405 |
| **`vein-native`** | **RowBinary + LZ4** | **1,853.7 ms** (1,845.4 / 1,895.3) | **539,465 rows/s** | **112.3 MiB/s** | **0.71 s** | **22.9 MiB** | 98.1 / 101.9 ms | **2.07 MiB** | 567,405 |
| **`vein-native`** | **JSON + Gzip6** | **2,367.7 ms** (2,363.5 / 2,373.4) | **422,353 rows/s** | **87.9 MiB/s** | **1.39 s** | **24.3 MiB** | 86.7 / 94.3 ms | **2.07 MiB** | 567,405 |
| **`vein-generic`** | **JSON + Gzip6** | **2,471.8 ms** (2,456.6 / 2,523.0) | **404,562 rows/s** | **84.2 MiB/s** | 1.49 s | **24.3 MiB** | 85.3 / 94.0 ms | **2.24 MiB** | 567,405 |
| Go `1.27` baseline | JSON + Gzip6 | 3,699.0 ms (3,682.2 / 3,857.8) | 270,342 rows/s | 56.3 MiB/s | 2.70 s | 59.6 MiB | — | 9.59 MiB | 567,405 |
| Rust `1.85` native baseline | JSON + Gzip6 | 3,705.4 ms (3,668.8 / 3,766.3) | 269,876 rows/s | 56.2 MiB/s | 2.65 s | 19.1 MiB | — | 0.68 MiB | 567,405 |
| **OTel Collector Contrib `0.167.0`**† | Native TCP + LZ4 | 4,962.4 ms (4,955.8 / 4,962.8) | 201,514 rows/s | 42.0 MiB/s | 12.51 s | 1,159.3 MiB | — | 390.8 MiB | 1,000,000 |
| **Vector `0.64.0`** | HTTP JSON + Gzip | 5,415.7 ms (5,412.9 / 5,456.0) | 184,647 rows/s | 38.4 MiB/s | 10.37 s | 265.0 MiB | — | 161.7 MiB | 567,405 |

† *OTel Collector Contrib `0.167.0` used `filelog` + `batch` + `clickhouse` (native TCP+LZ4) without filter/redaction processors (writing all 1,000,000 rows into `default.otelcol_logs`). Adding OTTL filter/redaction processors increases its CPU and memory further.*

---

## 2. Multi-Size Scaling Matrix (10k, 100k, 1M, 5M Logs)

### 10,000 Logs (2.08 MiB → 5,720 ClickHouse rows)

| Implementation | Median Wall (min / max) | Throughput | Ingestion | CPU-sec | Peak RSS | p50 / p99 Flush |
|---|---:|---:|---:|---:|---:|---:|
| `vein-native` (RowBinary+None) | **67.9 ms** (67.3 / 68.1) | **147,239 rows/s** | 30.7 MiB/s | 0.009 s | 14.9 MiB | 58.4 / 58.4 ms |
| `vein-native` (RowBinary+LZ4) | **77.4 ms** (76.7 / 77.4) | **129,276 rows/s** | 26.9 MiB/s | 0.010 s | 14.9 MiB | 67.5 / 67.5 ms |
| `vein-native` (JSON+Gzip6) | **79.1 ms** (78.1 / 89.1) | **126,440 rows/s** | 26.3 MiB/s | 0.018 s | 14.9 MiB | 61.7 / 61.7 ms |
| `vein-generic` (JSON+Gzip6) | 87.6 ms (78.4 / 87.8) | 114,211 rows/s | 23.8 MiB/s | 0.018 s | 14.9 MiB | 69.1 / 69.1 ms |
| Go `1.27` (JSON+Gzip6) | 98.0 ms (96.6 / 99.2) | 102,086 rows/s | 21.3 MiB/s | 0.040 s | 16.8 MiB | — |
| Rust `1.85` native (JSON+Gzip6) | 98.0 ms (97.2 / 98.6) | 102,005 rows/s | 21.2 MiB/s | 0.029 s | 15.0 MiB | — |

### 100,000 Logs (20.83 MiB → 56,995 ClickHouse rows)

| Implementation | Median Wall (min / max) | Throughput | Ingestion | CPU-sec | Peak RSS | p50 / p99 Flush |
|---|---:|---:|---:|---:|---:|---:|
| `vein-native` (RowBinary+None) | **227.5 ms** (227.3 / 237.4) | **439,491 rows/s** | 91.5 MiB/s | **0.075 s** | 30.0 MiB | 66.4 / 66.4 ms |
| `vein-native` (RowBinary+LZ4) | **247.2 ms** (237.5 / 249.5) | **404,485 rows/s** | 84.2 MiB/s | **0.078 s** | **16.3 MiB** | 63.6 / 63.6 ms |
| `vein-native` (JSON+Gzip6) | **248.4 ms** (248.1 / 249.0) | **402,498 rows/s** | 83.8 MiB/s | 0.147 s | 21.3 MiB | 11.7 / 11.7 ms |
| `vein-generic` (JSON+Gzip6) | 253.2 ms (252.2 / 255.7) | 394,906 rows/s | 82.2 MiB/s | 0.156 s | 21.4 MiB | 12.2 / 12.2 ms |
| Rust `1.85` native (JSON+Gzip6) | 380.8 ms (369.1 / 382.2) | 262,639 rows/s | 54.7 MiB/s | 0.272 s | 18.0 MiB | — |
| Go `1.27` (JSON+Gzip6) | 389.7 ms (379.7 / 392.6) | 256,603 rows/s | 53.4 MiB/s | 0.304 s | 50.3 MiB | — |
| OTel Collector Contrib `0.167.0`† | 1,426.7 ms (1,325.8 / 1,430.2) | 70,093 rows/s | 14.6 MiB/s | 1.64 s | 655.6 MiB | — |
| Vector `0.64.0` (VRL+Gzip) | 1,644.7 ms (1,642.4 / 1,646.2) | 60,803 rows/s | 12.7 MiB/s | 1.22 s | 191.2 MiB | — |

### 5,000,000 Logs (1,041.13 MiB / 1.02 GiB → 2,836,135 ClickHouse rows)

| Implementation | Median Wall (min / max) | Throughput | Ingestion | CPU-sec | Peak RSS | p50 / p99 Flush |
|---|---:|---:|---:|---:|---:|---:|
| **`vein-native` (RowBinary+LZ4)** | **9,187.4 ms** (9,074.8 / 9,234.0) | **544,225 rows/s** | **113.3 MiB/s** | **3.50 s** | **23.6 MiB** | 99.5 / 106.6 ms |
| **`vein-native` (JSON+Gzip6)** | **11,913.8 ms** (11,909.6 / 12,025.7) | **419,681 rows/s** | **87.4 MiB/s** | 6.86 s | 24.2 MiB | 88.8 / 110.3 ms |
| Go `1.27` (JSON+Gzip6) | 18,111.4 ms (18,086.4 / 18,287.6) | 276,068 rows/s | 57.5 MiB/s | 13.15 s | 59.1 MiB | — |
| Rust `1.85` native (JSON+Gzip6) | 18,364.7 ms (18,296.0 / 18,469.9) | 272,261 rows/s | 56.7 MiB/s | 13.13 s | 19.1 MiB | — |

*Notice Peak RSS stays flat at **23.6 MiB** even when streaming **1.02 GiB (5,000,000 rows)** into ClickHouse.*

---

## 3. Batch-Size Sweep (1M Logs into Live ClickHouse)

ClickHouse MergeTree commits one part per HTTP `INSERT`. Larger batches amortize synchronous part-commit overhead while keeping client CPU flat:

| `--batch-rows` | Wire Format | Median Wall (min / max) | Throughput | Ingestion | CPU-sec | Peak RSS | p50 / p99 Flush |
|---:|---|---:|---:|---:|---:|---:|---:|
| 10,000 | RowBinary + LZ4 | 4,588.1 ms (4,586.3 / 4,612.4) | 217,956 rows/s | 45.4 MiB/s | 0.75 s | 23.6 MiB | 67.9 / 70.2 ms |
| 10,000 | JSON + Gzip6 | 5,265.1 ms (5,250.6 / 5,395.8) | 189,928 rows/s | 39.5 MiB/s | 1.41 s | 23.6 MiB | 66.7 / 77.8 ms |
| 50,000 | RowBinary + LZ4 | 1,913.0 ms (1,902.0 / 1,916.4) | 522,740 rows/s | 108.9 MiB/s | 0.72 s | 23.6 MiB | 100.1 / 108.6 ms |
| 50,000 | JSON + Gzip6 | 2,421.7 ms (2,410.5 / 2,456.1) | 412,926 rows/s | 86.0 MiB/s | 1.41 s | 24.2 MiB | 85.3 / 95.4 ms |
| **100,000** | **RowBinary + LZ4** | **1,248.7 ms** (1,236.9 / 1,308.9) | **800,845 rows/s** | **166.8 MiB/s** | **0.72 s** | 36.2 MiB | 92.3 / 95.6 ms |
| 100,000 | JSON + Gzip6 | 2,264.2 ms (2,256.4 / 2,278.9) | 441,660 rows/s | 92.0 MiB/s | 1.42 s | 39.8 MiB | 139.9 / 149.7 ms |

---

## 4. Binary Size Optimization (Before / After)

Tested on the 1M-log RowBinary+LZ4 dry-run pipeline to verify zero throughput regression:

| Build Configuration | Binary Size | Delta vs Baseline | 1M Dry-Run Wall | Kept? |
|---|---:|---:|---:|---|
| Baseline (`--release --lto=thin`) | 2,198,368 B (2.10 MiB) | — | 745 ms | Replaced |
| **`--release --lto=full` + `strip -s`** (`vein-native`) | **2,166,408 B (2.07 MiB)** | **-1.5%** | **681 ms (-8.6% faster)** | **Yes (default)** |
| `--release --opt=s --lto=full` + `strip -s` | **1,604,328 B (1.53 MiB)** | **-27.0%** | 748 ms (+9.8% vs lto=full) | Optional size profile |
| `BLOOD_CPU=generic --release --lto=full` + `strip -s` | 2,344,584 B (2.24 MiB) | +6.7% | 674 ms | Portable x86-64 build |
| *Removed unused `kv` dep from `vein.tail`* | — | cleaner dep graph | 0% change | **Yes** |

Comparison release binaries: `vein` **2.07 MiB** · Rust minimal baseline **0.68 MiB** · Go minimal baseline **9.59 MiB** · Vector `0.64.0` **161.7 MiB** · OTel Collector Contrib `0.167.0` **390.8 MiB**.

---

## Reproducing

```bash
# 1. Start local ClickHouse on 127.0.0.1:18123 and create default.otel_logs (see schema/clickhouse.sql)
# 2. Generate datasets
python3 bench/gen_logs.py 1000000 bench/logs_1m.ndjson
# 3. Run E2E verification suite (6/6 live ClickHouse tests)
python3 bench/e2e_live_clickhouse.py
# 4. Run live multi-size matrix & batch sweep
python3 bench/run_live_matrix.py
python3 bench/run_batch_sweep.py
```
