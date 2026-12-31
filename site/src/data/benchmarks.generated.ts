// Generated from bench/*.csv by bench/render.py. Do not edit.
export interface BenchRow {
  workload: string; size: string; name: string; kind: string; logs: number; medianMs: number; minMs: number; maxMs: number;
  rowsPerSec: number; cpuSec: number; peakRssMib: number; binMib: number; verified: number; sustained: number | null; allRows: boolean;
}

export const PROVENANCE: string = "Measured on 2026-12-31 on an Intel Xeon (8 vCPU, 15 GiB RAM, Debian 13) with ClickHouse 27.1.1, median of 3 runs. The chvein binaries were development builds made before v0.1.1-alpha (2.6 MiB for OTLP and 2.07 MiB for NDJSON), not the release download, and have not been rerun yet.";

export const HEADLINE: { size: string; chvein: BenchRow; otel: BenchRow; cpu: string; memory: string } = {"size": "1M", "chvein": {"workload": "otlp", "size": "1M", "name": "chvein serve (RowBinary+LZ4, PII redact)", "kind": "chvein", "logs": 1000000, "medianMs": 715.7, "minMs": 689.7, "maxMs": 717.7, "rowsPerSec": 1397202, "cpuSec": 1.57, "peakRssMib": 166.6, "binMib": 2.6, "verified": 1000000, "sustained": 1628664, "allRows": false}, "otel": {"workload": "otlp", "size": "1M", "name": "OTel Collector Contrib 0.167.0 (otlp->ch TCP+LZ4)", "kind": "otel", "logs": 1000000, "medianMs": 940.6, "minMs": 920.8, "maxMs": 1019.4, "rowsPerSec": 1063128, "cpuSec": 4.76, "peakRssMib": 1443.7, "binMib": 390.78, "verified": 1000000, "sustained": 1268677, "allRows": false}, "cpu": "3.0x less", "memory": "8.7x less"};

export const OTLP: BenchRow[] = [
  {"workload": "otlp", "size": "100k", "name": "chvein serve (RowBinary+LZ4, PII redact)", "kind": "chvein", "logs": 100000, "medianMs": 163.1, "minMs": 153.8, "maxMs": 173.3, "rowsPerSec": 612934, "cpuSec": 0.17, "peakRssMib": 47.4, "binMib": 2.6, "verified": 100000, "sustained": null, "allRows": false},
  {"workload": "otlp", "size": "100k", "name": "chvein serve (RowBinary+LZ4, no-redact)", "kind": "chvein", "logs": 100000, "medianMs": 152.0, "minMs": 148.3, "maxMs": 167.9, "rowsPerSec": 657856, "cpuSec": 0.15, "peakRssMib": 50.4, "binMib": 2.6, "verified": 100000, "sustained": null, "allRows": false},
  {"workload": "otlp", "size": "100k", "name": "OTel Collector Contrib 0.167.0 (otlp->ch TCP+LZ4)", "kind": "otel", "logs": 100000, "medianMs": 231.2, "minMs": 216.2, "maxMs": 238.5, "rowsPerSec": 432599, "cpuSec": 0.7, "peakRssMib": 425.6, "binMib": 390.78, "verified": 100000, "sustained": null, "allRows": false},
  {"workload": "otlp", "size": "1M", "name": "chvein serve (RowBinary+LZ4, PII redact)", "kind": "chvein", "logs": 1000000, "medianMs": 715.7, "minMs": 689.7, "maxMs": 717.7, "rowsPerSec": 1397202, "cpuSec": 1.57, "peakRssMib": 166.6, "binMib": 2.6, "verified": 1000000, "sustained": 1628664, "allRows": false},
  {"workload": "otlp", "size": "1M", "name": "chvein serve (RowBinary+LZ4, no-redact)", "kind": "chvein", "logs": 1000000, "medianMs": 696.9, "minMs": 660.6, "maxMs": 770.2, "rowsPerSec": 1434914, "cpuSec": 1.23, "peakRssMib": 190.3, "binMib": 2.6, "verified": 1000000, "sustained": 1651679, "allRows": false},
  {"workload": "otlp", "size": "1M", "name": "OTel Collector Contrib 0.167.0 (otlp->ch TCP+LZ4)", "kind": "otel", "logs": 1000000, "medianMs": 940.6, "minMs": 920.8, "maxMs": 1019.4, "rowsPerSec": 1063128, "cpuSec": 4.76, "peakRssMib": 1443.7, "binMib": 390.78, "verified": 1000000, "sustained": 1268677, "allRows": false},
];

export const NDJSON: BenchRow[] = [
  {"workload": "ndjson", "size": "100k", "name": "chvein-native (RowBinary+LZ4)", "kind": "chvein", "logs": 100000, "medianMs": 247.2, "minMs": 237.5, "maxMs": 249.5, "rowsPerSec": 404485, "cpuSec": 0.078, "peakRssMib": 16.3, "binMib": 2.07, "verified": 56995, "sustained": null, "allRows": false},
  {"workload": "ndjson", "size": "100k", "name": "chvein-native (RowBinary+None)", "kind": "chvein", "logs": 100000, "medianMs": 227.5, "minMs": 227.3, "maxMs": 237.4, "rowsPerSec": 439491, "cpuSec": 0.075, "peakRssMib": 30.0, "binMib": 2.07, "verified": 56995, "sustained": null, "allRows": false},
  {"workload": "ndjson", "size": "100k", "name": "chvein-native (JSON+Gzip6)", "kind": "chvein", "logs": 100000, "medianMs": 248.4, "minMs": 248.1, "maxMs": 249.0, "rowsPerSec": 402498, "cpuSec": 0.147, "peakRssMib": 21.3, "binMib": 2.07, "verified": 56995, "sustained": null, "allRows": false},
  {"workload": "ndjson", "size": "100k", "name": "chvein-generic (JSON+Gzip6)", "kind": "chvein", "logs": 100000, "medianMs": 253.2, "minMs": 252.2, "maxMs": 255.7, "rowsPerSec": 394906, "cpuSec": 0.156, "peakRssMib": 21.4, "binMib": 2.24, "verified": 56995, "sustained": null, "allRows": false},
  {"workload": "ndjson", "size": "100k", "name": "OTel Collector Contrib 0.167.0 (Go, TCP+LZ4)", "kind": "otel", "logs": 100000, "medianMs": 1426.7, "minMs": 1325.8, "maxMs": 1430.2, "rowsPerSec": 70093, "cpuSec": 1.64, "peakRssMib": 655.6, "binMib": 390.8, "verified": 100000, "sustained": null, "allRows": true},
  {"workload": "ndjson", "size": "100k", "name": "Vector 0.64.0 (Rust, VRL+Gzip)", "kind": "vector", "logs": 100000, "medianMs": 1644.7, "minMs": 1642.4, "maxMs": 1646.2, "rowsPerSec": 60803, "cpuSec": 1.22, "peakRssMib": 191.2, "binMib": 161.7, "verified": 56995, "sustained": null, "allRows": false},
  {"workload": "ndjson", "size": "100k", "name": "Go 1.27 (JSON+Gzip6)", "kind": "go", "logs": 100000, "medianMs": 389.7, "minMs": 379.7, "maxMs": 392.6, "rowsPerSec": 256603, "cpuSec": 0.304, "peakRssMib": 50.3, "binMib": 9.59, "verified": 56995, "sustained": null, "allRows": false},
  {"workload": "ndjson", "size": "100k", "name": "Rust 1.85 native (JSON+Gzip6)", "kind": "rust", "logs": 100000, "medianMs": 380.8, "minMs": 369.1, "maxMs": 382.2, "rowsPerSec": 262639, "cpuSec": 0.272, "peakRssMib": 18.0, "binMib": 0.68, "verified": 56995, "sustained": null, "allRows": false},
  {"workload": "ndjson", "size": "1M", "name": "chvein-native (RowBinary+LZ4)", "kind": "chvein", "logs": 1000000, "medianMs": 1853.7, "minMs": 1845.4, "maxMs": 1895.3, "rowsPerSec": 539465, "cpuSec": 0.712, "peakRssMib": 22.9, "binMib": 2.07, "verified": 567405, "sustained": 560224, "allRows": false},
  {"workload": "ndjson", "size": "1M", "name": "chvein-native (RowBinary+None)", "kind": "chvein", "logs": 1000000, "medianMs": 1723.6, "minMs": 1692.8, "maxMs": 1742.7, "rowsPerSec": 580192, "cpuSec": 0.635, "peakRssMib": 48.8, "binMib": 2.07, "verified": 567405, "sustained": 601564, "allRows": false},
  {"workload": "ndjson", "size": "1M", "name": "chvein-native (JSON+Gzip6)", "kind": "chvein", "logs": 1000000, "medianMs": 2367.7, "minMs": 2363.5, "maxMs": 2373.4, "rowsPerSec": 422353, "cpuSec": 1.387, "peakRssMib": 24.3, "binMib": 2.07, "verified": 567405, "sustained": 424668, "allRows": false},
  {"workload": "ndjson", "size": "1M", "name": "chvein-generic (JSON+Gzip6)", "kind": "chvein", "logs": 1000000, "medianMs": 2471.8, "minMs": 2456.6, "maxMs": 2523.0, "rowsPerSec": 404562, "cpuSec": 1.485, "peakRssMib": 24.3, "binMib": 2.24, "verified": 567405, "sustained": 405661, "allRows": false},
  {"workload": "ndjson", "size": "1M", "name": "OTel Collector Contrib 0.167.0 (Go, TCP+LZ4)", "kind": "otel", "logs": 1000000, "medianMs": 4962.4, "minMs": 4955.8, "maxMs": 4962.8, "rowsPerSec": 201514, "cpuSec": 12.51, "peakRssMib": 1159.3, "binMib": 390.8, "verified": 1000000, "sustained": 254546, "allRows": true},
  {"workload": "ndjson", "size": "1M", "name": "Vector 0.64.0 (Rust, VRL+Gzip)", "kind": "vector", "logs": 1000000, "medianMs": 5415.7, "minMs": 5412.9, "maxMs": 5456.0, "rowsPerSec": 184647, "cpuSec": 10.37, "peakRssMib": 265.0, "binMib": 161.7, "verified": 567405, "sustained": 238663, "allRows": false},
  {"workload": "ndjson", "size": "1M", "name": "Go 1.27 (JSON+Gzip6)", "kind": "go", "logs": 1000000, "medianMs": 3699.0, "minMs": 3682.2, "maxMs": 3857.8, "rowsPerSec": 270342, "cpuSec": 2.7, "peakRssMib": 59.6, "binMib": 9.59, "verified": 567405, "sustained": 271960, "allRows": false},
  {"workload": "ndjson", "size": "1M", "name": "Rust 1.85 native (JSON+Gzip6)", "kind": "rust", "logs": 1000000, "medianMs": 3705.4, "minMs": 3668.8, "maxMs": 3766.3, "rowsPerSec": 269876, "cpuSec": 2.645, "peakRssMib": 19.1, "binMib": 0.68, "verified": 567405, "sustained": 270709, "allRows": false},
  {"workload": "ndjson", "size": "5M", "name": "chvein-native (RowBinary+LZ4)", "kind": "chvein", "logs": 5000000, "medianMs": 9187.4, "minMs": 9074.8, "maxMs": 9234.0, "rowsPerSec": 544225, "cpuSec": 3.495, "peakRssMib": 23.6, "binMib": 2.07, "verified": 2836135, "sustained": 548086, "allRows": false},
  {"workload": "ndjson", "size": "5M", "name": "chvein-native (JSON+Gzip6)", "kind": "chvein", "logs": 5000000, "medianMs": 11913.8, "minMs": 11909.6, "maxMs": 12025.7, "rowsPerSec": 419681, "cpuSec": 6.859, "peakRssMib": 24.2, "binMib": 2.07, "verified": 2836135, "sustained": 420045, "allRows": false},
  {"workload": "ndjson", "size": "5M", "name": "Go 1.27 (JSON+Gzip6)", "kind": "go", "logs": 5000000, "medianMs": 18111.4, "minMs": 18086.4, "maxMs": 18287.6, "rowsPerSec": 276068, "cpuSec": 13.151, "peakRssMib": 59.1, "binMib": 9.59, "verified": 2836135, "sustained": 276497, "allRows": false},
  {"workload": "ndjson", "size": "5M", "name": "Rust 1.85 native (JSON+Gzip6)", "kind": "rust", "logs": 5000000, "medianMs": 18364.7, "minMs": 18296.0, "maxMs": 18469.9, "rowsPerSec": 272261, "cpuSec": 13.134, "peakRssMib": 19.1, "binMib": 0.68, "verified": 2836135, "sustained": 272465, "allRows": false},
];

export const WORKERS: { mode: string; workers: number; rowsPerSec: number; cpuSec: number; peakRssMib: number }[] = [
  {"mode": "dry-run", "workers": 1, "rowsPerSec": 1522680, "cpuSec": 0.66, "peakRssMib": 28.5},
  {"mode": "dry-run", "workers": 2, "rowsPerSec": 2120325, "cpuSec": 0.81, "peakRssMib": 112.9},
  {"mode": "dry-run", "workers": 4, "rowsPerSec": 2796576, "cpuSec": 0.81, "peakRssMib": 114.9},
  {"mode": "dry-run", "workers": 8, "rowsPerSec": 3112011, "cpuSec": 0.83, "peakRssMib": 112.1},
  {"mode": "live-ch", "workers": 1, "rowsPerSec": 796171, "cpuSec": 0.69, "peakRssMib": 36.6},
  {"mode": "live-ch", "workers": 2, "rowsPerSec": 1332360, "cpuSec": 0.83, "peakRssMib": 129.7},
  {"mode": "live-ch", "workers": 4, "rowsPerSec": 1392385, "cpuSec": 0.83, "peakRssMib": 142.2},
  {"mode": "live-ch", "workers": 8, "rowsPerSec": 1445812, "cpuSec": 0.84, "peakRssMib": 142.1},
];
