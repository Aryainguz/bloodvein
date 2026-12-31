// All numbers verbatim from bench/RESULTS.md and bench/*.csv
// Measured on Intel Xeon (8 vCPU, 15 GiB RAM, Debian 13, glibc 2.41), live ClickHouse 27.1.1.2884, 3-run median, 100% SELECT count() verified.

export interface OtlpRow {
  scale: '100k' | '1M';
  collector: string;
  shortName: string;
  isChvein: boolean;
  footnote?: boolean;
  rows: number;
  medianMs: number;
  minMs: number;
  maxMs: number;
  sendMs: number;
  rowsPerSec: number;
  cpuSec: number;
  peakRssMib: number;
  binMib: number;
  chVerified: number;
}

export const OTLP_BENCHMARKS: OtlpRow[] = [
  {
    scale: '100k',
    collector: 'chvein serve (RowBinary+LZ4, --no-redact)',
    shortName: 'chvein serve (no-redact)',
    isChvein: true,
    rows: 100000,
    medianMs: 152.0,
    minMs: 148.3,
    maxMs: 167.9,
    sendMs: 39.4,
    rowsPerSec: 657856,
    cpuSec: 0.15,
    peakRssMib: 50.4,
    binMib: 2.69,
    chVerified: 100000,
  },
  {
    scale: '100k',
    collector: 'chvein serve (RowBinary+LZ4, PII redact)',
    shortName: 'chvein serve (PII redact)',
    isChvein: true,
    rows: 100000,
    medianMs: 163.1,
    minMs: 153.8,
    maxMs: 173.3,
    sendMs: 41.3,
    rowsPerSec: 612934,
    cpuSec: 0.17,
    peakRssMib: 47.4,
    binMib: 2.69,
    chVerified: 100000,
  },
  {
    scale: '100k',
    collector: 'OTel Collector Contrib 0.167.0 (otlp->ch TCP+LZ4)',
    shortName: 'OTelCol Contrib 0.167.0',
    isChvein: false,
    footnote: true,
    rows: 100000,
    medianMs: 231.2,
    minMs: 216.2,
    maxMs: 238.5,
    sendMs: 35.1,
    rowsPerSec: 432599,
    cpuSec: 0.7,
    peakRssMib: 425.6,
    binMib: 390.78,
    chVerified: 100000,
  },
  {
    scale: '1M',
    collector: 'chvein serve (RowBinary+LZ4, --no-redact)',
    shortName: 'chvein serve (no-redact)',
    isChvein: true,
    rows: 1000000,
    medianMs: 696.9,
    minMs: 660.6,
    maxMs: 770.2,
    sendMs: 353.2,
    rowsPerSec: 1434914,
    cpuSec: 1.23,
    peakRssMib: 190.3,
    binMib: 2.69,
    chVerified: 1000000,
  },
  {
    scale: '1M',
    collector: 'chvein serve (RowBinary+LZ4, PII redact)',
    shortName: 'chvein serve (PII redact)',
    isChvein: true,
    rows: 1000000,
    medianMs: 715.7,
    minMs: 689.7,
    maxMs: 717.7,
    sendMs: 414.3,
    rowsPerSec: 1397202,
    cpuSec: 1.57,
    peakRssMib: 166.6,
    binMib: 2.69,
    chVerified: 1000000,
  },
  {
    scale: '1M',
    collector: 'OTel Collector Contrib 0.167.0 (otlp->ch TCP+LZ4)',
    shortName: 'OTelCol Contrib 0.167.0',
    isChvein: false,
    footnote: true,
    rows: 1000000,
    medianMs: 940.6,
    minMs: 920.8,
    maxMs: 1019.4,
    sendMs: 751.2,
    rowsPerSec: 1063128,
    cpuSec: 4.76,
    peakRssMib: 1443.7,
    binMib: 390.78,
    chVerified: 1000000,
  },
];

export type DatasetKey = '1M' | '5M' | '100k' | '10k';

export interface NdjsonRow {
  dataset: DatasetKey;
  inputMib: number;
  impl: string;
  isChvein: boolean;
  footnote?: boolean;
  medianMs: number;
  minMs: number;
  maxMs: number;
  rowsPerSec: number;
  mibPerSec: number;
  cpuSec: number;
  peakRssMib: number;
  binMib: number;
  chVerified: number;
}

export const NDJSON_MATRIX: NdjsonRow[] = [
  // 1M (208.23 MiB)
  { dataset: '1M', inputMib: 208.23, impl: 'chvein-native (RowBinary+LZ4, 100k batch, --workers 8)', isChvein: true, medianMs: 691.7, minMs: 685.3, maxMs: 764.7, rowsPerSec: 1445812, mibPerSec: 301.1, cpuSec: 0.84, peakRssMib: 142.1, binMib: 2.69, chVerified: 567405 },
  { dataset: '1M', inputMib: 208.23, impl: 'chvein-native (RowBinary+LZ4, 100k batch, --workers 1)', isChvein: true, medianMs: 1248.7, minMs: 1236.9, maxMs: 1308.9, rowsPerSec: 800845, mibPerSec: 166.8, cpuSec: 0.72, peakRssMib: 36.2, binMib: 2.69, chVerified: 567405 },
  { dataset: '1M', inputMib: 208.23, impl: 'chvein-native (RowBinary+None, 50k batch)', isChvein: true, medianMs: 1723.6, minMs: 1692.8, maxMs: 1742.7, rowsPerSec: 580192, mibPerSec: 120.8, cpuSec: 0.64, peakRssMib: 48.8, binMib: 2.07, chVerified: 567405 },
  { dataset: '1M', inputMib: 208.23, impl: 'chvein-native (RowBinary+LZ4, 50k batch)', isChvein: true, medianMs: 1853.7, minMs: 1845.4, maxMs: 1895.3, rowsPerSec: 539465, mibPerSec: 112.3, cpuSec: 0.71, peakRssMib: 22.9, binMib: 2.07, chVerified: 567405 },
  { dataset: '1M', inputMib: 208.23, impl: 'chvein-native (JSON+Gzip6, 50k batch)', isChvein: true, medianMs: 2367.7, minMs: 2363.5, maxMs: 2373.4, rowsPerSec: 422353, mibPerSec: 87.9, cpuSec: 1.39, peakRssMib: 24.3, binMib: 2.07, chVerified: 567405 },
  { dataset: '1M', inputMib: 208.23, impl: 'chvein-generic (JSON+Gzip6, 50k batch)', isChvein: true, medianMs: 2471.8, minMs: 2456.6, maxMs: 2523.0, rowsPerSec: 404562, mibPerSec: 84.2, cpuSec: 1.49, peakRssMib: 24.3, binMib: 2.24, chVerified: 567405 },
  { dataset: '1M', inputMib: 208.23, impl: 'Go 1.27 baseline (JSON+Gzip6)', isChvein: false, medianMs: 3699.0, minMs: 3682.2, maxMs: 3857.8, rowsPerSec: 270342, mibPerSec: 56.3, cpuSec: 2.7, peakRssMib: 59.6, binMib: 9.59, chVerified: 567405 },
  { dataset: '1M', inputMib: 208.23, impl: 'Rust 1.85 native baseline (JSON+Gzip6)', isChvein: false, medianMs: 3705.4, minMs: 3668.8, maxMs: 3766.3, rowsPerSec: 269876, mibPerSec: 56.2, cpuSec: 2.65, peakRssMib: 19.1, binMib: 0.68, chVerified: 567405 },
  { dataset: '1M', inputMib: 208.23, impl: 'OTel Collector Contrib 0.167.0 (filelog->ch TCP+LZ4)', isChvein: false, footnote: true, medianMs: 4962.4, minMs: 4955.8, maxMs: 4962.8, rowsPerSec: 201514, mibPerSec: 42.0, cpuSec: 12.51, peakRssMib: 1159.3, binMib: 390.8, chVerified: 1000000 },
  { dataset: '1M', inputMib: 208.23, impl: 'Vector 0.64.0 (Rust, VRL filter+redact+Gzip)', isChvein: false, medianMs: 5415.7, minMs: 5412.9, maxMs: 5456.0, rowsPerSec: 184647, mibPerSec: 38.4, cpuSec: 10.37, peakRssMib: 265.0, binMib: 161.7, chVerified: 567405 },

  // 5M (1,041.13 MiB)
  { dataset: '5M', inputMib: 1041.13, impl: 'chvein-native (RowBinary+LZ4, 50k batch)', isChvein: true, medianMs: 9187.4, minMs: 9074.8, maxMs: 9234.0, rowsPerSec: 544225, mibPerSec: 113.3, cpuSec: 3.5, peakRssMib: 23.6, binMib: 2.07, chVerified: 2836135 },
  { dataset: '5M', inputMib: 1041.13, impl: 'chvein-native (JSON+Gzip6, 50k batch)', isChvein: true, medianMs: 11913.8, minMs: 11909.6, maxMs: 12025.7, rowsPerSec: 419681, mibPerSec: 87.4, cpuSec: 6.86, peakRssMib: 24.2, binMib: 2.07, chVerified: 2836135 },
  { dataset: '5M', inputMib: 1041.13, impl: 'Go 1.27 baseline (JSON+Gzip6)', isChvein: false, medianMs: 18111.4, minMs: 18086.4, maxMs: 18287.6, rowsPerSec: 276068, mibPerSec: 57.5, cpuSec: 13.15, peakRssMib: 59.1, binMib: 9.59, chVerified: 2836135 },
  { dataset: '5M', inputMib: 1041.13, impl: 'Rust 1.85 native baseline (JSON+Gzip6)', isChvein: false, medianMs: 18364.7, minMs: 18296.0, maxMs: 18469.9, rowsPerSec: 272261, mibPerSec: 56.7, cpuSec: 13.13, peakRssMib: 19.1, binMib: 0.68, chVerified: 2836135 },

  // 100k (20.83 MiB)
  { dataset: '100k', inputMib: 20.83, impl: 'chvein-native (RowBinary+None)', isChvein: true, medianMs: 227.5, minMs: 227.3, maxMs: 237.4, rowsPerSec: 439491, mibPerSec: 91.5, cpuSec: 0.08, peakRssMib: 30.0, binMib: 2.07, chVerified: 56995 },
  { dataset: '100k', inputMib: 20.83, impl: 'chvein-native (RowBinary+LZ4)', isChvein: true, medianMs: 247.2, minMs: 237.5, maxMs: 249.5, rowsPerSec: 404485, mibPerSec: 84.2, cpuSec: 0.08, peakRssMib: 16.3, binMib: 2.07, chVerified: 56995 },
  { dataset: '100k', inputMib: 20.83, impl: 'chvein-native (JSON+Gzip6)', isChvein: true, medianMs: 248.4, minMs: 248.1, maxMs: 249.0, rowsPerSec: 402498, mibPerSec: 83.8, cpuSec: 0.15, peakRssMib: 21.3, binMib: 2.07, chVerified: 56995 },
  { dataset: '100k', inputMib: 20.83, impl: 'Rust 1.85 native baseline (JSON+Gzip6)', isChvein: false, medianMs: 380.8, minMs: 369.1, maxMs: 382.2, rowsPerSec: 262639, mibPerSec: 54.7, cpuSec: 0.27, peakRssMib: 18.0, binMib: 0.68, chVerified: 56995 },
  { dataset: '100k', inputMib: 20.83, impl: 'Go 1.27 baseline (JSON+Gzip6)', isChvein: false, medianMs: 389.7, minMs: 379.7, maxMs: 392.6, rowsPerSec: 256603, mibPerSec: 53.4, cpuSec: 0.3, peakRssMib: 50.3, binMib: 9.59, chVerified: 56995 },
  { dataset: '100k', inputMib: 20.83, impl: 'OTel Collector Contrib 0.167.0 (filelog->ch TCP+LZ4)', isChvein: false, footnote: true, medianMs: 1426.7, minMs: 1325.8, maxMs: 1430.2, rowsPerSec: 70093, mibPerSec: 14.6, cpuSec: 1.64, peakRssMib: 655.6, binMib: 390.8, chVerified: 100000 },
  { dataset: '100k', inputMib: 20.83, impl: 'Vector 0.64.0 (Rust, VRL filter+redact+Gzip)', isChvein: false, medianMs: 1644.7, minMs: 1642.4, maxMs: 1646.2, rowsPerSec: 60803, mibPerSec: 12.7, cpuSec: 1.22, peakRssMib: 191.2, binMib: 161.7, chVerified: 56995 },

  // 10k (2.08 MiB)
  { dataset: '10k', inputMib: 2.08, impl: 'chvein-native (RowBinary+None)', isChvein: true, medianMs: 67.9, minMs: 67.3, maxMs: 68.1, rowsPerSec: 147239, mibPerSec: 30.7, cpuSec: 0.01, peakRssMib: 14.9, binMib: 2.07, chVerified: 5720 },
  { dataset: '10k', inputMib: 2.08, impl: 'chvein-native (RowBinary+LZ4)', isChvein: true, medianMs: 77.4, minMs: 76.7, maxMs: 77.4, rowsPerSec: 129276, mibPerSec: 26.9, cpuSec: 0.01, peakRssMib: 14.9, binMib: 2.07, chVerified: 5720 },
  { dataset: '10k', inputMib: 2.08, impl: 'chvein-native (JSON+Gzip6)', isChvein: true, medianMs: 79.1, minMs: 78.1, maxMs: 89.1, rowsPerSec: 126440, mibPerSec: 26.3, cpuSec: 0.02, peakRssMib: 14.9, binMib: 2.07, chVerified: 5720 },
  { dataset: '10k', inputMib: 2.08, impl: 'Go 1.27 baseline (JSON+Gzip6)', isChvein: false, medianMs: 98.0, minMs: 96.6, maxMs: 99.2, rowsPerSec: 102086, mibPerSec: 21.3, cpuSec: 0.04, peakRssMib: 16.8, binMib: 9.59, chVerified: 5720 },
  { dataset: '10k', inputMib: 2.08, impl: 'Rust 1.85 native baseline (JSON+Gzip6)', isChvein: false, medianMs: 98.0, minMs: 97.2, maxMs: 98.6, rowsPerSec: 102005, mibPerSec: 21.2, cpuSec: 0.03, peakRssMib: 15.0, binMib: 0.68, chVerified: 5720 },
];

export interface WorkerRow {
  mode: 'dry-run' | 'live-ch';
  workers: number;
  medianMs: number;
  minMs: number;
  maxMs: number;
  speedup: number;
  rowsPerSec: number;
  mibPerSec: number;
  cpuSec: number;
  peakRssMib: number;
}

export const WORKER_SCALING: WorkerRow[] = [
  { mode: 'dry-run', workers: 1, medianMs: 656.7, minMs: 655.7, maxMs: 661.9, speedup: 1.0, rowsPerSec: 1522680, mibPerSec: 317.1, cpuSec: 0.66, peakRssMib: 28.5 },
  { mode: 'dry-run', workers: 2, medianMs: 471.6, minMs: 458.4, maxMs: 549.3, speedup: 1.39, rowsPerSec: 2120325, mibPerSec: 441.5, cpuSec: 0.81, peakRssMib: 112.9 },
  { mode: 'dry-run', workers: 4, medianMs: 357.6, minMs: 338.1, maxMs: 366.3, speedup: 1.84, rowsPerSec: 2796576, mibPerSec: 582.3, cpuSec: 0.81, peakRssMib: 114.9 },
  { mode: 'dry-run', workers: 8, medianMs: 321.3, minMs: 293.4, maxMs: 339.3, speedup: 2.04, rowsPerSec: 3112011, mibPerSec: 648.0, cpuSec: 0.83, peakRssMib: 112.1 },
  { mode: 'live-ch', workers: 1, medianMs: 1256.0, minMs: 1168.6, maxMs: 1265.8, speedup: 1.0, rowsPerSec: 796171, mibPerSec: 165.8, cpuSec: 0.69, peakRssMib: 36.6 },
  { mode: 'live-ch', workers: 2, medianMs: 750.5, minMs: 734.3, maxMs: 754.9, speedup: 1.67, rowsPerSec: 1332360, mibPerSec: 277.4, cpuSec: 0.83, peakRssMib: 129.7 },
  { mode: 'live-ch', workers: 4, medianMs: 718.2, minMs: 696.7, maxMs: 745.4, speedup: 1.75, rowsPerSec: 1392385, mibPerSec: 289.9, cpuSec: 0.83, peakRssMib: 142.2 },
  { mode: 'live-ch', workers: 8, medianMs: 691.7, minMs: 685.3, maxMs: 764.7, speedup: 1.82, rowsPerSec: 1445812, mibPerSec: 301.1, cpuSec: 0.84, peakRssMib: 142.1 },
];

export const BINARY_SIZES = [
  { name: 'chvein-small-linux-x86_64 (release download)', sizeMib: 2.22, note: 'Portable size-optimized build', isChvein: true },
  { name: 'chvein-native (--release --lto=full + strip)', sizeMib: 2.69, note: 'Local build optimized for the host CPU', isChvein: true },
  { name: 'chvein-linux-x86_64 (release download)', sizeMib: 2.91, note: 'Portable x86-64 build', isChvein: true },
  { name: 'Rust 1.85 baseline (minimal shipper)', sizeMib: 0.68, note: 'NDJSON-only custom baseline', isChvein: false },
  { name: 'Go 1.27 baseline (minimal shipper)', sizeMib: 9.59, note: 'NDJSON-only custom baseline', isChvein: false },
  { name: 'Vector 0.64.0 (official release)', sizeMib: 161.7, note: 'Full multi-sink collector', isChvein: false },
  { name: 'OTelCol Contrib 0.167.0 (full contrib)', sizeMib: 390.8, note: 'Full contrib distribution', isChvein: false },
];

export const PROMETHEUS_METRICS = [
  { name: 'chvein_rows_in_total', type: 'counter', desc: 'Total log records received (OTLP + file tail)' },
  { name: 'chvein_rows_out_total', type: 'counter', desc: 'Total log records encoded and queued for ClickHouse' },
  { name: 'chvein_rows_dropped_total', type: 'counter', desc: 'Total log records dropped by filter predicates' },
  { name: 'chvein_rows_redacted_total', type: 'counter', desc: 'Total log records processed through PII redaction' },
  { name: 'chvein_rows_malformed_total', type: 'counter', desc: 'Total malformed NDJSON lines skipped' },
  { name: 'chvein_batches_flushed_total', type: 'counter', desc: 'Total batches successfully committed to ClickHouse' },
  { name: 'chvein_retries_total', type: 'counter', desc: 'Total ClickHouse HTTP batch retries' },
  { name: 'chvein_dlq_batches_total', type: 'counter', desc: 'Total batches spilled to dead-letter queue' },
  { name: 'chvein_queue_depth', type: 'gauge', desc: 'Current buffered rows waiting to flush' },
  { name: 'chvein_http_requests_total{endpoint,status}', type: 'counter', desc: 'HTTP requests by endpoint and status (200, 400, 413, 429)' },
  { name: 'chvein_flush_latency_seconds', type: 'histogram', desc: 'ClickHouse batch flush latency (5ms -> 2.5s + +Inf)' },
];

export const CLI_COMMANDS = [
  { cmd: 'chvein serve [OPTIONS]', desc: 'Long-lived OTLP/HTTP (:4318/v1/logs) + live file-tail daemon' },
  { cmd: 'chvein ship [FILE|-] [OPTIONS]', desc: 'High-throughput batch/stream NDJSON shipper (--workers N)' },
  { cmd: 'chvein otlp <FILE> [OPTIONS]', desc: 'One-shot OTLP protobuf/JSON (+ gzip) file ingest' },
  { cmd: 'chvein init [OPTIONS]', desc: 'Create ClickStack / HyperDX 16-col otel_logs table' },
  { cmd: 'chvein dlq-replay <DIR> [OPTIONS]', desc: 'Replay .dlq batches into ClickHouse (deletes only on HTTP 200)' },
  { cmd: 'chvein check-config [OPTIONS]', desc: 'Fail-fast TOML/env config validation (exits 2 on errors)' },
  { cmd: 'chvein bench <FILE> [OPTIONS]', desc: 'Local dry-run pipeline benchmark' },
];
