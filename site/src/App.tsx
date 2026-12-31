import React, { useState } from 'react';
import { Badge, CodeBlock, Separator } from '@clickhouse/click-ui';
import {
  CLI_COMMANDS,
  DatasetKey,
  NDJSON_MATRIX,
  OTLP_BENCHMARKS,
  PROMETHEUS_METRICS,
  WORKER_SCALING,
} from './data/benchmarks';
import { LogExplorerHero } from './components/LogExplorerHero';
import { BinarySizeChart, OtlpComparisonCharts, WorkerScalingChart } from './components/BenchmarkCharts';
import { ArchitectureDiagram } from './components/ArchitectureDiagram';

const REPO_URL = 'https://github.com/Aryainguz/bloodvein';
const BLOOD_URL = 'https://blood-lang.org';

type QuickstartTab = 'compose' | 'serve' | 'ship' | 'otel' | 'toml';

const QUICKSTART_SNIPPETS: Record<QuickstartTab, { label: string; lang: string; code: string }> = {
  compose: {
    label: 'Docker Compose',
    lang: 'bash',
    code: `# 1. Build stripped release binaries (requires Blood 0.0.28+)
./scripts/build-release.sh

# 2. Start ClickHouse + vein serve on :4318 (auto-creates ClickStack otel_logs table)
docker compose -f deploy/docker-compose.yml up -d

# Optional: include HyperDX UI on http://localhost:8080
docker compose -f deploy/docker-compose.yml --profile hyperdx up -d

# 3. Verify health & Prometheus metrics
curl -sS http://127.0.0.1:4318/healthz
curl -sS http://127.0.0.1:4318/metrics`,
  },
  serve: {
    label: 'vein serve',
    lang: 'bash',
    code: `# Multi-core SO_REUSEPORT OTLP/HTTP + live file-tail daemon
./bin/vein-native serve \\
  --listen 0.0.0.0:4318 \\
  --endpoint http://127.0.0.1:8123 \\
  --table otel_logs \\
  --schema clickstack \\
  --format rowbinary \\
  --compression lz4 \\
  --batch-rows 50000 \\
  --flush-ms 200 \\
  --create-table`,
  },
  ship: {
    label: 'vein ship',
    lang: 'bash',
    code: `# High-throughput parallel NDJSON shipping with filter + PII redaction + DLQ
./bin/vein-native ship /var/log/app/events.ndjson \\
  --endpoint http://127.0.0.1:8123 \\
  --table otel_logs \\
  --format rowbinary --compression lz4 \\
  --batch-rows 100000 --workers 4 \\
  --min-status 400 --min-latency 500 --min-severity error --match-any \\
  --checkpoint /var/lib/vein/app.ckpt \\
  --dlq /var/spool/vein/dlq`,
  },
  otel: {
    label: 'OTel SDK Env',
    lang: 'bash',
    code: `# Point any OpenTelemetry SDK (Go, Python, Node, Java, Rust) directly at vein:
export OTEL_EXPORTER_OTLP_ENDPOINT="http://127.0.0.1:4318"
export OTEL_EXPORTER_OTLP_PROTOCOL="http/protobuf"
export OTEL_LOGS_EXPORTER="otlp"

# vein accepts application/x-protobuf and application/json on POST /v1/logs
# with bounded Content-Encoding: gzip decompression (16 MiB cap).`,
  },
  toml: {
    label: 'vein.toml',
    lang: 'toml',
    code: `[server]
host = "0.0.0.0"
port = 4318
max_queue_rows = 200000
max_body_bytes = 16777216
workers = 0               # 0 = auto-detect CPU shards (up to 8)
create_table = true       # auto-create ClickStack 16-col otel_logs

[clickhouse]
endpoint = "http://127.0.0.1:8123"
database = "default"
table = "otel_logs"

[batch]
max_rows = 50000
max_bytes = 33554432
flush_interval_ms = 1000
format = "rowbinary"      # rowbinary | json
compression = "lz4"       # lz4 | gzip | none
schema = "clickstack"     # clickstack (16-col) | compact (11-col)

[redact]
emails = true
bearer_tokens = true
api_keys = true
replacement = "[REDACTED]"`,
  },
};

export default function App() {
  const [otlpScale, setOtlpScale] = useState<'1M' | '100k'>('1M');
  const [ndjsonDataset, setNdjsonDataset] = useState<DatasetKey>('1M');
  const [qsTab, setQsTab] = useState<QuickstartTab>('compose');

  const otlpRows = OTLP_BENCHMARKS.filter((r) => r.scale === otlpScale);
  const ndjsonRows = NDJSON_MATRIX.filter((r) => r.dataset === ndjsonDataset);
  const currentSnippet = QUICKSTART_SNIPPETS[qsTab];

  return (
    <div style={{ minHeight: '100vh', background: 'var(--vein-bg)', color: 'var(--vein-text)' }}>
      {/* Top Bar */}
      <header className="vein-nav">
        <div className="vein-nav-inner">
          <a href="#top" className="vein-brand">
            <span className="vein-brand-mark">v</span>
            <span>vein</span>
            <Badge text="Blood 0.0.28" state="neutral" size="sm" />
            <Badge text="ClickStack" state="warning" size="sm" />
          </a>

          <nav className="vein-nav-links" aria-label="Primary navigation">
            <a href="#benchmarks">Benchmarks</a>
            <a href="#architecture">Architecture</a>
            <a href="#quickstart">Quickstart</a>
            <a href="#reference">Reference</a>
            <a href="#caveats">Caveats</a>
          </nav>

          <div className="vein-nav-right">
            <a href={REPO_URL} target="_blank" rel="noreferrer" className="vein-gh-link">
              <svg width="15" height="15" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
                <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8z" />
              </svg>
              GitHub
            </a>
          </div>
        </div>
      </header>

      <main id="top">
        {/* Hero */}
        <section className="vein-hero">
          <div className="vein-container">
            <div className="vein-hero-top">
              <div>
                <div className="vein-kicker">
                  <span className="vein-pulse" />
                  <span>ZERO-GC LOG GATEWAY FOR CLICKHOUSE &amp; HYPERDX</span>
                </div>
                <h1 className="vein-hero-title">
                  2.6 MiB OTLP &amp; NDJSON ingest at <span className="accent">1.43M rows/s</span>.
                </h1>
                <p className="vein-hero-lead">
                  <code>vein</code> ingests OTLP/HTTP protobuf and live-tailed NDJSON, filters noise and redacts PII in-flight, and streams native <code>RowBinary + LZ4</code> directly into ClickStack <code>otel_logs</code>. Written in{' '}
                  <a href={BLOOD_URL} target="_blank" rel="noreferrer" style={{ color: '#FAFF69', textDecoration: 'underline', textUnderlineOffset: 3 }}>
                    Blood
                  </a>.
                </p>
                <div className="vein-hero-actions">
                  <a href="#quickstart" className="vein-btn-primary">
                    Quickstart
                  </a>
                  <a href="#benchmarks" className="vein-btn-secondary">
                    Live ClickHouse Benchmarks
                  </a>
                  <a href={REPO_URL} target="_blank" rel="noreferrer" className="vein-btn-secondary">
                    Aryainguz/bloodvein
                  </a>
                </div>
              </div>

              <div className="vein-stat-strip" aria-label="Measured headline metrics">
                <div className="vein-stat-card highlight">
                  <div className="vein-stat-val">1,434,914/s</div>
                  <div className="vein-stat-label">1M OTLP Protobuf Ingest</div>
                  <div className="vein-stat-sub">1.35× faster than OTelCol (696.9 ms)</div>
                </div>
                <div className="vein-stat-card">
                  <div className="vein-stat-val">190 MiB</div>
                  <div className="vein-stat-label">Peak RSS at 1M OTLP</div>
                  <div className="vein-stat-sub">vs 1,443.7 MiB OTelCol (7.6× less)</div>
                </div>
                <div className="vein-stat-card">
                  <div className="vein-stat-val">1.23 s</div>
                  <div className="vein-stat-label">Total CPU (1M OTLP)</div>
                  <div className="vein-stat-sub">vs 4.76 s OTelCol (3.87× less)</div>
                </div>
                <div className="vein-stat-card">
                  <div className="vein-stat-val">2.60 MiB</div>
                  <div className="vein-stat-label">Stripped Release Binary</div>
                  <div className="vein-stat-sub">1.93 MiB (--opt=s) · 150× smaller</div>
                </div>
              </div>
            </div>

            <LogExplorerHero />
          </div>
        </section>

        {/* Benchmarks */}
        <section id="benchmarks" className="vein-section">
          <div className="vein-container">
            <div className="vein-section-head">
              <div>
                <div className="vein-section-tag">Measured End-to-End</div>
                <h2 className="vein-section-title">Live ClickHouse 27.1.1 Benchmarks</h2>
                <p className="vein-section-desc">
                  Every number below is a 3-run median against live ClickHouse 27.1.1.2884 (MergeTree, Intel Xeon 8 vCPU, 15 GiB RAM, Debian 13) with 100% <code>SELECT count()</code> verification after every run. Raw CSVs live in <code>bench/</code>.
                </p>
              </div>
            </div>

            {/* 1. OTLP Protobuf */}
            <div className="vein-subsection" style={{ marginTop: 0 }}>
              <div className="vein-subsection-head">
                <div>
                  <h3 className="vein-subsection-title">
                    1. Live OTLP/HTTP Protobuf + Gzip → ClickStack <code>otel_logs</code>
                  </h3>
                  <div style={{ fontSize: 12.5, color: 'var(--vein-text-muted)', marginTop: 2 }}>
                    8 identical HTTP/1.1 keep-alive sender threads · 1,000 logs/req · 50k batch · 200 ms flush timeout
                  </div>
                </div>
                <div className="seg-tabs" role="tablist" aria-label="OTLP benchmark scale">
                  <button
                    type="button"
                    role="tab"
                    aria-selected={otlpScale === '1M'}
                    className={`seg-tab ${otlpScale === '1M' ? 'active' : ''}`}
                    onClick={() => setOtlpScale('1M')}
                  >
                    1M Logs (15.88 MiB wire)
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={otlpScale === '100k'}
                    className={`seg-tab ${otlpScale === '100k' ? 'active' : ''}`}
                    onClick={() => setOtlpScale('100k')}
                  >
                    100k Logs (1.59 MiB wire)
                  </button>
                </div>
              </div>

              <OtlpComparisonCharts scale={otlpScale} />

              <div className="data-panel">
                <div className="data-table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Collector ({otlpScale} logs)</th>
                        <th className="num">Median Wall (min / max)</th>
                        <th className="num">Send</th>
                        <th className="num">Throughput</th>
                        <th className="num">CPU-sec</th>
                        <th className="num">Peak RSS</th>
                        <th className="num">Binary</th>
                        <th className="num">CH Rows</th>
                      </tr>
                    </thead>
                    <tbody>
                      {otlpRows.map((r, idx) => (
                        <tr key={r.collector} className={r.isVein ? 'vein-row' : ''}>
                          <td style={{ fontWeight: r.isVein ? 600 : 400 }}>
                            {r.collector}
                            {r.footnote ? '†' : ''}
                          </td>
                          <td className={`num ${idx === 0 ? 'best' : ''}`}>
                            {r.medianMs.toFixed(1)} ms{' '}
                            <span style={{ color: 'var(--vein-text-dim)', fontWeight: 400 }}>
                              ({r.minMs.toFixed(1)}/{r.maxMs.toFixed(1)})
                            </span>
                          </td>
                          <td className="num muted">{r.sendMs.toFixed(1)} ms</td>
                          <td className={`num ${idx === 0 ? 'best' : ''}`}>{r.rowsPerSec.toLocaleString()} rows/s</td>
                          <td className={`num ${r.isVein ? 'best' : ''}`}>{r.cpuSec.toFixed(2)} s</td>
                          <td className={`num ${r.isVein ? 'best' : ''}`}>{r.peakRssMib.toFixed(1)} MiB</td>
                          <td className="num">{r.binMib.toFixed(2)} MiB</td>
                          <td className="num muted">{r.chVerified.toLocaleString()}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
              <div className="footnote-box">
                <strong>† Parity note:</strong> OTel Collector Contrib <code>0.167.0</code> ran <code>otlp → batch → clickhouse</code> (native TCP + LZ4) <strong>without</strong> filter or PII redaction processors; its binary size (390.8 MiB) is the full contrib distribution (a custom OCB build would be smaller). Even with full PII redaction enabled, <code>vein serve</code> is <strong>1.42× faster at 100k</strong> and <strong>1.31× faster at 1M</strong>.
              </div>
            </div>

            {/* 2. NDJSON Matrix */}
            <div className="vein-subsection">
              <div className="vein-subsection-head">
                <div>
                  <h3 className="vein-subsection-title">2. NDJSON File Shipping Matrix (10k → 5M Logs)</h3>
                  <div style={{ fontSize: 12.5, color: 'var(--vein-text-muted)', marginTop: 2 }}>
                    Filter: <code>status &gt;= 400 OR latency_ms &gt;= 500 OR severity &gt;= ERROR</code> (~56.7% pass-through) + 5-field PII redaction
                  </div>
                </div>
                <div className="seg-tabs" role="tablist" aria-label="NDJSON dataset size">
                  {(['1M', '5M', '100k', '10k'] as DatasetKey[]).map((k) => (
                    <button
                      key={k}
                      type="button"
                      role="tab"
                      aria-selected={ndjsonDataset === k}
                      className={`seg-tab ${ndjsonDataset === k ? 'active' : ''}`}
                      onClick={() => setNdjsonDataset(k)}
                    >
                      {k}
                    </button>
                  ))}
                </div>
              </div>

              <div className="data-panel">
                <div className="data-table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Implementation ({ndjsonDataset} · {ndjsonRows[0]?.inputMib.toFixed(2)} MiB)</th>
                        <th className="num">Median Wall (min / max)</th>
                        <th className="num">Throughput</th>
                        <th className="num">Ingest</th>
                        <th className="num">CPU-sec</th>
                        <th className="num">Peak RSS</th>
                        <th className="num">Binary</th>
                        <th className="num">CH Rows</th>
                      </tr>
                    </thead>
                    <tbody>
                      {ndjsonRows.map((r, idx) => (
                        <tr key={r.impl} className={r.isVein ? 'vein-row' : ''}>
                          <td style={{ fontWeight: r.isVein ? 600 : 400 }}>
                            {r.impl}
                            {r.footnote ? '†' : ''}
                          </td>
                          <td className={`num ${idx === 0 ? 'best' : ''}`}>
                            {r.medianMs.toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} ms{' '}
                            <span style={{ color: 'var(--vein-text-dim)', fontWeight: 400 }}>
                              ({r.minMs.toFixed(1)}/{r.maxMs.toFixed(1)})
                            </span>
                          </td>
                          <td className={`num ${idx === 0 ? 'best' : ''}`}>{r.rowsPerSec.toLocaleString()} rows/s</td>
                          <td className="num">{r.mibPerSec.toFixed(1)} MiB/s</td>
                          <td className="num">{r.cpuSec.toFixed(2)} s</td>
                          <td className="num">{r.peakRssMib.toFixed(1)} MiB</td>
                          <td className="num muted">{r.binMib.toFixed(2)} MiB</td>
                          <td className="num muted">{r.chVerified.toLocaleString()}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
              <div className="footnote-box">
                <strong>† Parity note:</strong> OTel Collector Contrib ran <code>filelog → batch → clickhouse</code> without filter or redaction (inserting all 1,000,000 rows vs 567,405 filtered + redacted rows for vein and Vector). Go 1.27 and Rust 1.85 baselines are idiomatic stdlib / <code>serde_json</code> + <code>flate2</code> shippers, not tuned SIMD builds. On the like-for-like <code>JSON + Gzip6</code> 50k-batch path, vein is <strong>1.56× faster</strong> than both baselines and <strong>2.29× faster</strong> than Vector 0.64 with <strong>11× less RAM</strong>.
              </div>
            </div>

            {/* 3. Worker Scaling + Binary Sizes */}
            <div className="vein-subsection">
              <div className="grid-2">
                <WorkerScalingChart />
                <BinarySizeChart />
              </div>

              <div className="data-panel" style={{ marginTop: 16 }}>
                <div className="data-table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Mode (1M NDJSON, RowBinary+LZ4, 100k batch)</th>
                        <th className="num">--workers</th>
                        <th className="num">Median Wall</th>
                        <th className="num">Speedup</th>
                        <th className="num">Throughput</th>
                        <th className="num">Ingest</th>
                        <th className="num">CPU-sec</th>
                        <th className="num">Peak RSS</th>
                      </tr>
                    </thead>
                    <tbody>
                      {WORKER_SCALING.map((r) => (
                        <tr key={`${r.mode}-${r.workers}`} className={r.mode === 'live-ch' && r.workers === 8 ? 'vein-row' : ''}>
                          <td className="vein-mono">{r.mode === 'live-ch' ? 'Live ClickHouse' : '--dry-run'}</td>
                          <td className="num">{r.workers}</td>
                          <td className="num">{r.medianMs.toFixed(1)} ms</td>
                          <td className={`num ${r.speedup >= 1.7 ? 'best' : ''}`}>{r.speedup.toFixed(2)}×</td>
                          <td className={`num ${r.workers === 8 ? 'best' : ''}`}>{r.rowsPerSec.toLocaleString()} rows/s</td>
                          <td className="num">{r.mibPerSec.toFixed(1)} MiB/s</td>
                          <td className="num muted">{r.cpuSec.toFixed(2)} s</td>
                          <td className="num muted">{r.peakRssMib.toFixed(1)} MiB</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
              <div className="footnote-box">
                Live ClickHouse scaling plateaus around <strong>1.45M rows/s (301.1 MiB/s, 1.82×)</strong> past 4 workers because single-table ClickHouse insert latency dominates, while dry-run scales to <strong>3.11M rows/s (648 MiB/s, 2.04×)</strong>. Use <code>--workers 1</code> for minimal 36.6 MiB RSS, or <code>--workers 4</code>/<code>8</code> to cut live wall-time nearly in half.
              </div>
            </div>
          </div>
        </section>

        {/* Architecture */}
        <section id="architecture" className="vein-section">
          <div className="vein-container">
            <div className="vein-section-head">
              <div>
                <div className="vein-section-tag">Pipeline Design</div>
                <h2 className="vein-section-title">Lock-Free Shards + 4-Way Pipelined Flushers</h2>
                <p className="vein-section-desc">
                  Each <code>SO_REUSEPORT</code> shard runs gzip inflation, hand-written protobuf/JSON decoding, filter predicates, PII redaction, and RowBinary encoding entirely off the shared mutex. Full batches dispatch immediately over a bounded channel to 4 concurrent ClickHouse HTTP flushers.
                </p>
              </div>
            </div>

            <div style={{ overflowX: 'auto' }}>
              <ArchitectureDiagram />
            </div>
          </div>
        </section>

        {/* Quickstart */}
        <section id="quickstart" className="vein-section">
          <div className="vein-container">
            <div className="vein-section-head">
              <div>
                <div className="vein-section-tag">Deploy in 60 Seconds</div>
                <h2 className="vein-section-title">Quickstart</h2>
                <p className="vein-section-desc">
                  Run via Docker Compose (with optional HyperDX profile), standalone binary, Kubernetes DaemonSet (<code>deploy/k8s-daemonset.yaml</code>), or systemd (<code>deploy/vein.service</code>).
                </p>
              </div>
              <div className="seg-tabs" role="tablist" aria-label="Quickstart examples">
                {(Object.keys(QUICKSTART_SNIPPETS) as QuickstartTab[]).map((k) => (
                  <button
                    key={k}
                    type="button"
                    role="tab"
                    aria-selected={qsTab === k}
                    className={`seg-tab ${qsTab === k ? 'active' : ''}`}
                    onClick={() => setQsTab(k)}
                  >
                    {QUICKSTART_SNIPPETS[k].label}
                  </button>
                ))}
              </div>
            </div>

            <div className="code-shell">
              <div className="code-shell-head">
                <span className="vein-mono" style={{ fontSize: 12, color: 'var(--vein-text-muted)' }}>
                  {currentSnippet.label}
                </span>
                <Badge text={currentSnippet.lang} state="neutral" size="sm" />
              </div>
              <CodeBlock language={currentSnippet.lang} showLineNumbers>
                {currentSnippet.code}
              </CodeBlock>
            </div>
          </div>
        </section>

        {/* Config & Metrics Reference */}
        <section id="reference" className="vein-section">
          <div className="vein-container">
            <div className="vein-section-head">
              <div>
                <div className="vein-section-tag">Operations</div>
                <h2 className="vein-section-title">CLI Subcommands &amp; Prometheus <code>/metrics</code></h2>
                <p className="vein-section-desc">
                  Fail-fast TOML config (<code>deploy/vein.toml.example</code>) with <code>VEIN_*</code> env overrides, Kubernetes probes on <code>/healthz</code> &amp; <code>/readyz</code>, and Prometheus exposition on <code>GET /metrics</code>.
                </p>
              </div>
            </div>

            <div className="grid-2">
              <div className="data-panel">
                <div className="data-table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Subcommand</th>
                        <th>Purpose</th>
                      </tr>
                    </thead>
                    <tbody>
                      {CLI_COMMANDS.map((c) => (
                        <tr key={c.cmd}>
                          <td className="vein-mono" style={{ color: 'var(--vein-yellow)', whiteSpace: 'nowrap', fontSize: 12 }}>
                            {c.cmd}
                          </td>
                          <td style={{ color: 'var(--vein-text-muted)', fontSize: 12.5 }}>{c.desc}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="data-panel">
                <div className="data-table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Metric</th>
                        <th>Type</th>
                        <th>Description</th>
                      </tr>
                    </thead>
                    <tbody>
                      {PROMETHEUS_METRICS.map((m) => (
                        <tr key={m.name}>
                          <td className="vein-mono" style={{ fontSize: 11.5, color: 'var(--vein-text)' }}>
                            {m.name}
                          </td>
                          <td>
                            <Badge
                              text={m.type}
                              state={m.type === 'histogram' ? 'warning' : m.type === 'gauge' ? 'info' : 'neutral'}
                              size="sm"
                            />
                          </td>
                          <td style={{ color: 'var(--vein-text-muted)', fontSize: 12 }}>{m.desc}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* When to use + Honest Caveats */}
        <section id="caveats" className="vein-section">
          <div className="vein-container">
            <div className="vein-section-head">
              <div>
                <div className="vein-section-tag">Engineering Tradeoffs</div>
                <h2 className="vein-section-title">When to Use <code>vein</code> — and Honest Caveats</h2>
              </div>
            </div>

            <div className="grid-2">
              <div className="spec-card" style={{ borderTop: '2px solid var(--vein-yellow)' }}>
                <h3>
                  <Badge text="USE VEIN" state="success" size="sm" />
                  <span>Right fit</span>
                </h3>
                <ul className="spec-list">
                  <li>
                    <strong>ClickHouse / ClickStack (HyperDX) log pipelines</strong> ingesting OTLP/HTTP protobuf, OTLP JSON, or live-tailed NDJSON.
                  </li>
                  <li>
                    <strong>Memory-tight DaemonSets or edge nodes</strong> where <strong>23–190 MiB RSS</strong> vs <strong>265–1,444 MiB</strong> directly cuts fleet spend.
                  </li>
                  <li>
                    <strong>Pre-insert noise filtering &amp; PII redaction</strong> before ClickHouse storage, with native <code>RowBinary + LZ4</code> wire speed.
                  </li>
                </ul>
              </div>

              <div className="spec-card" style={{ borderTop: '2px solid var(--vein-border-strong)' }}>
                <h3>
                  <Badge text="USE VECTOR / OTELCOL" state="neutral" size="sm" />
                  <span>Not the right fit</span>
                </h3>
                <ul className="spec-list">
                  <li>
                    <strong>50+ heterogeneous sources/sinks</strong> (Kafka, S3, Datadog, Splunk, Prometheus remote-write, traces &amp; metrics).
                  </li>
                  <li>
                    <strong>Strict OTLP/gRPC (<code>:4317</code>) requirement</strong> where you cannot set <code>OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf</code>.
                  </li>
                  <li>
                    <strong>Native in-process TLS / mTLS</strong> without a sidecar or reverse proxy (Envoy, Caddy, nginx, WireGuard).
                  </li>
                </ul>
              </div>
            </div>

            <div className="caveat-grid">
              <div className="caveat-item">
                <h4>1. No OTLP/gRPC (:4317) yet</h4>
                <p>
                  <code>vein serve</code> implements OTLP/HTTP protobuf &amp; JSON on <code>:4318/v1/logs</code>. Configure OTel SDKs with <code>OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf</code>.
                </p>
              </div>
              <div className="caveat-item">
                <h4>2. Plain HTTP only (no native TLS)</h4>
                <p>
                  Blood <code>0.0.28</code>&apos;s TLS package is unaudited, so <code>vein</code> explicitly rejects <code>https://</code> ClickHouse endpoints at startup (exit code 2) rather than silently downgrading. Terminate TLS in a local proxy/mesh.
                </p>
              </div>
              <div className="caveat-item">
                <h4>3. At-least-once delivery &amp; size-based rotation</h4>
                <p>
                  Atomic checkpoints advance only after ClickHouse commits; file rotation is detected via <code>size &lt; offset</code> (inode tracking planned once Blood exposes <code>stat.ino</code>).
                </p>
              </div>
              <div className="caveat-item">
                <h4>4. Blood 0.0.28 pre-alpha toolchain</h4>
                <p>
                  Built with Blood <code>0.0.28</code>. Pin the exact compiler version in CI when building from source; 32 unit/fuzz tests + 6 live ClickHouse E2E tests guard every release.
                </p>
              </div>
            </div>
          </div>
        </section>
      </main>

      <Separator size="xs" />

      <footer className="vein-footer">
        <div className="vein-container vein-footer-inner">
          <div className="vein-mono" style={{ fontSize: 12 }}>
            <span style={{ color: 'var(--vein-yellow)', fontWeight: 700 }}>vein</span> · MIT License · Built with{' '}
            <a href={BLOOD_URL} target="_blank" rel="noreferrer" style={{ color: 'var(--vein-text)' }}>
              Blood 0.0.28
            </a>{' '}
            &amp; ClickHouse Click UI
          </div>
          <div className="vein-footer-links">
            <a href={REPO_URL} target="_blank" rel="noreferrer">
              GitHub Repository
            </a>
            <a href={`${REPO_URL}/blob/main/bench/RESULTS.md`} target="_blank" rel="noreferrer">
              Full RESULTS.md
            </a>
            <a href={`${REPO_URL}/blob/main/deploy/vein.toml.example`} target="_blank" rel="noreferrer">
              vein.toml.example
            </a>
            <a href={BLOOD_URL} target="_blank" rel="noreferrer">
              blood-lang.org
            </a>
          </div>
        </div>
      </footer>
    </div>
  );
}
