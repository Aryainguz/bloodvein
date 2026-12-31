import { useState } from 'react';
import { CodeBlock } from '@clickhouse/click-ui';
import {
  CLI_COMMANDS,
  DatasetKey,
  NDJSON_MATRIX,
  OTLP_BENCHMARKS,
  PROMETHEUS_METRICS,
  WORKER_SCALING,
} from './data/benchmarks';
import { BinarySizeChart, OtlpComparisonCharts, WorkerScalingChart } from './components/BenchmarkCharts';
import { ArchitectureDiagram } from './components/ArchitectureDiagram';
import { BrandMark } from './components/BrandMark';

const REPO_URL = 'https://github.com/Aryainguz/chvein';
const BLOOD_URL = 'https://blood-lang.org';

type QuickstartTab = 'compose' | 'serve' | 'ship' | 'otel' | 'toml';

const QUICKSTART: Record<QuickstartTab, { label: string; lang: string; code: string }> = {
  compose: {
    label: 'Docker Compose',
    lang: 'bash',
    code: `# 1. Build stripped release binaries (requires Blood 0.0.28)
./scripts/build-release.sh

# 2. Start ClickHouse + chvein serve on :4318 (auto-creates ClickStack otel_logs)
docker compose -f deploy/docker-compose.yml up -d

# Optional: include HyperDX UI on http://localhost:8080
docker compose -f deploy/docker-compose.yml --profile hyperdx up -d

# 3. Verify health and Prometheus metrics
curl -sS http://127.0.0.1:4318/healthz
curl -sS http://127.0.0.1:4318/metrics`,
  },
  serve: {
    label: 'chvein serve',
    lang: 'bash',
    code: `./bin/chvein-native serve \\
  --listen 127.0.0.1:4318 \\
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
    label: 'chvein ship',
    lang: 'bash',
    code: `./bin/chvein-native ship test/fixtures/smoke.ndjson \\
  --endpoint http://127.0.0.1:8123 \\
  --table otel_logs \\
  --schema clickstack \\
  --format rowbinary --compression lz4 \\
  --min-status 400 --min-latency 500 --min-severity error --match-any \\
  --checkpoint /tmp/chvein.ckpt \\
  --dlq /tmp/chvein-dlq`,
  },
  otel: {
    label: 'OTel SDK',
    lang: 'bash',
    code: `export OTEL_EXPORTER_OTLP_ENDPOINT="http://127.0.0.1:4318"
export OTEL_EXPORTER_OTLP_PROTOCOL="http/protobuf"
export OTEL_LOGS_EXPORTER="otlp"`,
  },
  toml: {
    label: 'chvein.toml',
    lang: 'toml',
    code: `[server]
host = "0.0.0.0"
port = 4318
max_queue_rows = 1000000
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
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const otlpRows = OTLP_BENCHMARKS.filter((r) => r.scale === otlpScale);
  const ndjsonRows = NDJSON_MATRIX.filter((r) => r.dataset === ndjsonDataset);
  const snippet = QUICKSTART[qsTab];

  return (
    <div style={{ minHeight: '100vh', background: 'var(--ch-bg)', color: 'var(--ch-text)' }}>
      {/* Navigation */}
      <header className="ch-nav">
        <div className="ch-nav-inner">
          <a href="#top" className="ch-brand">
            <BrandMark />
            <span>chvein</span>
          </a>

          <nav className="ch-nav-links" aria-label="Primary navigation">
            <a href="#benchmarks">Benchmarks</a>
            <a href="#architecture">Architecture</a>
            <a href="#quickstart">Quickstart</a>
            <a href="#reference">Reference</a>
            <a href="#caveats">Caveats</a>
          </nav>

          <div className="ch-nav-actions">
            <button
              type="button"
              className="ch-nav-menu-btn"
              aria-label="Toggle navigation menu"
              aria-expanded={mobileMenuOpen}
              onClick={() => setMobileMenuOpen((v) => !v)}
            >
              {mobileMenuOpen ? '✕' : '☰'}
            </button>
            <a href={REPO_URL} target="_blank" rel="noreferrer" className="ch-nav-gh">
              <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
                <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8z" />
              </svg>
              <span className="ch-nav-gh-label">GitHub</span>
            </a>
            <a href="#quickstart" className="ch-btn-primary sm">
              Get started
            </a>
          </div>
        </div>
        {mobileMenuOpen && (
          <nav className="ch-mobile-nav" aria-label="Mobile navigation">
            <a href="#benchmarks" onClick={() => setMobileMenuOpen(false)}>Benchmarks</a>
            <a href="#architecture" onClick={() => setMobileMenuOpen(false)}>Architecture</a>
            <a href="#quickstart" onClick={() => setMobileMenuOpen(false)}>Quickstart</a>
            <a href="#reference" onClick={() => setMobileMenuOpen(false)}>Reference</a>
            <a href="#caveats" onClick={() => setMobileMenuOpen(false)}>Caveats</a>
          </nav>
        )}
      </header>

      <main id="top">
        {/* Hero */}
        <section className="ch-hero">
          <div className="ch-container">
            <div className="ch-hero-grid">
              <div>
                <div className="ch-eyebrow">ClickHouse &amp; ClickStack-focused log gateway written in Blood</div>
                <h1 className="ch-h1">
                  Ingest <span className="yellow">1.43M logs/s</span>.
                  <br />
                  With a 2.69 MiB binary.
                </h1>
                <p className="ch-hero-lead">
                  chvein is a zero-GC OTLP/HTTP protobuf and NDJSON log gateway written in Blood. It filters noise, redacts PII in-flight, and streams native RowBinary + LZ4 directly into ClickStack&apos;s 16-column otel_logs table.
                </p>
                <div className="ch-hero-cta">
                  <a href="#quickstart" className="ch-btn-primary">
                    Get started
                  </a>
                  <a href={REPO_URL} target="_blank" rel="noreferrer" className="ch-btn-outline">
                    View on GitHub
                  </a>
                </div>
                <div className="ch-hero-note">
                  Built with <a href={BLOOD_URL} target="_blank" rel="noreferrer">Blood 0.0.28</a> · MIT License · Verified on ClickHouse 27.1.1
                </div>
              </div>

              <div className="ch-terminal" aria-label="chvein serve OTLP ingest output">
                <div className="ch-terminal-head">
                  <strong>chvein serve</strong>
                  <span>:4318/v1/logs → otel_logs</span>
                </div>
                <div className="ch-terminal-body">
                  <div><span className="dim">$</span> chvein serve --format rowbinary --compression lz4</div>
                  <div className="dim">listen=0.0.0.0:4318 shards=8 flushers=4 table=default.otel_logs</div>
                  <div style={{ height: 10 }} />
                  <div><span className="ylw">POST /v1/logs</span> <span className="dim">application/x-protobuf (gzip)</span></div>
                  <div><span className="red">ERROR</span> checkout-svc 502 · user=<span className="ylw">[REDACTED]</span> → <span className="grn">RowBinary</span></div>
                  <div><span className="ylw">WARN </span> payments-api 429 · key=<span className="ylw">[REDACTED]</span> → <span className="grn">RowBinary</span></div>
                  <div className="dim">INFO  api-gateway  200 · 12ms (dropped by filter)</div>
                  <div style={{ height: 10 }} />
                  <div className="dim"># 1,000,000 OTLP protobuf logs → ClickHouse 27.1.1 (3-run median)</div>
                  <div>wall=<span className="ylw">696.9ms</span>  rate=<span className="ylw">1,434,914/s</span>  cpu=<span className="grn">1.23s</span>  rss=<span className="grn">190.3MiB</span></div>
                </div>
              </div>
            </div>
          </div>

          {/* Hairline-divided Metrics Strip */}
          <div className="ch-strip">
            <div className="ch-container">
              <div className="ch-strip-grid">
                <div className="ch-strip-item accent">
                  <div className="ch-strip-num">1.43M / s</div>
                  <div className="ch-strip-label">1M OTLP Protobuf ingest</div>
                  <div className="ch-strip-sub">1.35× faster than OTelCol (696.9 ms)</div>
                </div>
                <div className="ch-strip-item">
                  <div className="ch-strip-num">190 MiB</div>
                  <div className="ch-strip-label">Peak memory at 1M OTLP</div>
                  <div className="ch-strip-sub">7.6× less than OTelCol (1,443.7 MiB)</div>
                </div>
                <div className="ch-strip-item">
                  <div className="ch-strip-num">1.23 s</div>
                  <div className="ch-strip-label">Total CPU for 1M OTLP</div>
                  <div className="ch-strip-sub">3.87× less (3.03× with PII redact)</div>
                </div>
                <div className="ch-strip-item">
                  <div className="ch-strip-num">2.69 MiB</div>
                  <div className="ch-strip-label">Stripped release binary</div>
                  <div className="ch-strip-sub">2.22 MiB small download · ~145× smaller</div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Benchmarks */}
        <section id="benchmarks" className="ch-section">
          <div className="ch-container">
            <div className="ch-section-head">
              <div>
                <h2 className="ch-h2">Live ClickHouse 27.1.1 benchmarks</h2>
                <p className="ch-lead">
                  All live ClickHouse numbers below are 3-run medians measured end-to-end against ClickHouse 27.1.1.2884 (worker scaling also includes dry-run rows labeled explicitly) (MergeTree, 8 vCPU Intel Xeon, 15 GiB RAM, Debian 13), with 100% <code>SELECT count()</code> verification after every run. Raw CSVs are committed in <code>bench/</code>.
                </p>
              </div>
            </div>

            {/* 1. OTLP Protobuf */}
            <div className="ch-subhead">
              <div>
                <h3 className="ch-h3">OTLP/HTTP Protobuf + Gzip into ClickStack otel_logs</h3>
                <div className="ch-subcopy">
                  8 identical HTTP/1.1 keep-alive sender threads · 1,000 logs/request · 50k batch · 200 ms flush timeout
                </div>
              </div>
              <div className="ch-tabs" role="tablist" aria-label="OTLP scale">
                <button
                  type="button"
                  role="tab"
                  aria-selected={otlpScale === '1M'}
                  className={`ch-tab ${otlpScale === '1M' ? 'active' : ''}`}
                  onClick={() => setOtlpScale('1M')}
                >
                  1M logs (15.88 MiB wire)
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={otlpScale === '100k'}
                  className={`ch-tab ${otlpScale === '100k' ? 'active' : ''}`}
                  onClick={() => setOtlpScale('100k')}
                >
                  100k logs (1.59 MiB wire)
                </button>
              </div>
            </div>

            <OtlpComparisonCharts scale={otlpScale} />

            <div className="ch-table-wrap">
              <table className="ch-table">
                <thead>
                  <tr>
                    <th>Collector ({otlpScale} logs)</th>
                    <th className="num">Median wall (min / max)</th>
                    <th className="num">Send</th>
                    <th className="num">Throughput</th>
                    <th className="num">CPU</th>
                    <th className="num">Peak RSS</th>
                    <th className="num">Binary</th>
                    <th className="num">Verified</th>
                  </tr>
                </thead>
                <tbody>
                  {otlpRows.map((r, i) => (
                    <tr key={r.collector} className={r.isChvein ? 'is-chvein' : ''}>
                      <td>
                        {r.collector}
                        {r.footnote ? '†' : ''}
                      </td>
                      <td className={`num ${i === 0 ? 'hi' : ''}`}>
                        {r.medianMs.toFixed(1)} ms{' '}
                        <span style={{ color: 'var(--ch-text-muted)', fontWeight: 400 }}>
                          ({r.minMs.toFixed(1)}/{r.maxMs.toFixed(1)})
                        </span>
                      </td>
                      <td className="num">{r.sendMs.toFixed(1)} ms</td>
                      <td className={`num ${i === 0 ? 'hi' : ''}`}>{r.rowsPerSec.toLocaleString()} / s</td>
                      <td className={`num ${r.isChvein ? 'hi' : ''}`}>{r.cpuSec.toFixed(2)} s</td>
                      <td className={`num ${r.isChvein ? 'hi' : ''}`}>{r.peakRssMib.toFixed(1)} MiB</td>
                      <td className="num">{r.binMib.toFixed(2)} MiB</td>
                      <td className="num">{r.chVerified.toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="ch-footnote">
              <strong>† Parity note:</strong> OpenTelemetry Collector Contrib <code>0.167.0</code> ran <code>otlp → batch → clickhouse</code> (native TCP + LZ4) without filter or PII redaction processors; its binary size (390.8 MiB) is the full contrib distribution. Even with full PII redaction enabled, <code>chvein serve</code> is <strong>1.42× faster at 100k</strong> and <strong>1.31× faster at 1M</strong>.
            </div>

            {/* 2. NDJSON Matrix */}
            <div className="ch-subhead" style={{ marginTop: 72 }}>
              <div>
                <h3 className="ch-h3">NDJSON file shipping matrix (10k → 5M logs)</h3>
                <div className="ch-subcopy">
                  Filter: status ≥ 400 OR latency ≥ 500ms OR severity ≥ ERROR (~56.7% kept) + 5-field PII redaction
                </div>
              </div>
              <div className="ch-tabs" role="tablist" aria-label="NDJSON dataset">
                {(['1M', '5M', '100k', '10k'] as DatasetKey[]).map((k) => (
                  <button
                    key={k}
                    type="button"
                    role="tab"
                    aria-selected={ndjsonDataset === k}
                    className={`ch-tab ${ndjsonDataset === k ? 'active' : ''}`}
                    onClick={() => setNdjsonDataset(k)}
                  >
                    {k}
                  </button>
                ))}
              </div>
            </div>

            <div className="ch-table-wrap">
              <table className="ch-table">
                <thead>
                  <tr>
                    <th>Implementation ({ndjsonDataset} · {ndjsonRows[0]?.inputMib.toFixed(2)} MiB)</th>
                    <th className="num">Median wall (min / max)</th>
                    <th className="num">Throughput</th>
                    <th className="num">Ingest</th>
                    <th className="num">CPU</th>
                    <th className="num">Peak RSS</th>
                    <th className="num">Binary</th>
                    <th className="num">Verified</th>
                  </tr>
                </thead>
                <tbody>
                  {ndjsonRows.map((r, i) => (
                    <tr key={r.impl} className={r.isChvein ? 'is-chvein' : ''}>
                      <td>
                        {r.impl}
                        {r.footnote ? '†' : ''}
                      </td>
                      <td className={`num ${i === 0 ? 'hi' : ''}`}>
                        {r.medianMs.toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} ms{' '}
                        <span style={{ color: 'var(--ch-text-muted)', fontWeight: 400 }}>
                          ({r.minMs.toFixed(1)}/{r.maxMs.toFixed(1)})
                        </span>
                      </td>
                      <td className={`num ${i === 0 ? 'hi' : ''}`}>{r.rowsPerSec.toLocaleString()} / s</td>
                      <td className="num">{r.mibPerSec.toFixed(1)} MiB/s</td>
                      <td className="num">{r.cpuSec.toFixed(2)} s</td>
                      <td className="num">{r.peakRssMib.toFixed(1)} MiB</td>
                      <td className="num">{r.binMib.toFixed(2)} MiB</td>
                      <td className="num">{r.chVerified.toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="ch-footnote">
              <strong>† Parity note:</strong> OTel Collector Contrib ran <code>filelog → batch → clickhouse</code> without filter or redaction (inserting 100% of rows vs ~56.7% filtered + redacted rows for chvein and Vector; for the selected <code>{ndjsonDataset}</code> dataset, verified ClickHouse row counts are shown in the rightmost column). Go 1.27 and Rust 1.85 baselines are idiomatic stdlib / <code>serde_json</code> + <code>flate2</code> shippers, not tuned SIMD builds. On the like-for-like <code>JSON + Gzip6</code> 50k-batch path, chvein is <strong>1.56× faster</strong> than both baselines and <strong>2.29× faster</strong> than Vector 0.64 with <strong>11× less RAM</strong>.
            </div>

            {/* 3. Worker scaling + Binary footprint */}
            <div style={{ marginTop: 72 }}>
              <div className="ch-chart-grid-2">
                <WorkerScalingChart />
                <BinarySizeChart />
              </div>

              <div className="ch-table-wrap">
                <table className="ch-table">
                  <thead>
                    <tr>
                      <th>Mode (1M NDJSON, RowBinary+LZ4, 100k batch)</th>
                      <th className="num">--workers</th>
                      <th className="num">Median wall</th>
                      <th className="num">Speedup</th>
                      <th className="num">Throughput</th>
                      <th className="num">Ingest</th>
                      <th className="num">CPU</th>
                      <th className="num">Peak RSS</th>
                    </tr>
                  </thead>
                  <tbody>
                    {WORKER_SCALING.map((r) => (
                      <tr key={`${r.mode}-${r.workers}`} className={r.mode === 'live-ch' && r.workers === 8 ? 'is-chvein' : ''}>
                        <td>{r.mode === 'live-ch' ? 'Live ClickHouse' : 'Dry-run'}</td>
                        <td className="num">{r.workers}</td>
                        <td className="num">{r.medianMs.toFixed(1)} ms</td>
                        <td className={`num ${r.speedup >= 1.7 ? 'hi' : ''}`}>{r.speedup.toFixed(2)}×</td>
                        <td className={`num ${r.workers === 8 ? 'hi' : ''}`}>{r.rowsPerSec.toLocaleString()} / s</td>
                        <td className="num">{r.mibPerSec.toFixed(1)} MiB/s</td>
                        <td className="num">{r.cpuSec.toFixed(2)} s</td>
                        <td className="num">{r.peakRssMib.toFixed(1)} MiB</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="ch-footnote">
                Live ClickHouse scaling plateaus near <strong>1.45M rows/s (301.1 MiB/s, 1.82×)</strong> past 4 workers because single-table ClickHouse insert latency dominates; dry-run scales to <strong>3.11M rows/s (648.0 MiB/s, 2.04×)</strong>. Use <code>--workers 1</code> for minimal 36.6 MiB RSS, or <code>--workers 4</code>/<code>8</code> for peak throughput.
              </div>
            </div>
          </div>
        </section>

        {/* Signature Yellow Band — Why chvein */}
        <section className="ch-yellow-band" aria-label="Core architecture highlights">
          <div className="ch-container">
            <div className="ch-yellow-inner">
              <div className="ch-eyebrow" style={{ marginBottom: 10 }}>Built for ClickStack from day one</div>
              <h2 className="ch-h2">No GC pauses. No 390 MiB collector footprint.</h2>
              <div className="ch-yellow-grid">
                <div className="ch-yellow-cell">
                  <h3>Exact 16-column ClickStack schema</h3>
                  <p>
                    <code>chvein init</code> and <code>--create-table</code> emit the official HyperDX / OpenTelemetry <code>otel_logs</code> DDL (<code>DateTime64(9)</code>, <code>Map(LowCardinality(String), String)</code>, <code>ZSTD(3)</code> codecs, bloom indexes). Logs show up in HyperDX immediately.
                  </p>
                </div>
                <div className="ch-yellow-cell">
                  <h3>Zero-dependency OTLP protobuf decoder</h3>
                  <p>
                    Hand-written, fuzz-hardened protobuf wire parser for <code>POST /v1/logs</code> with bounded 16 MiB gzip inflation and HTTP 413 / 429 backpressure.
                  </p>
                </div>
                <div className="ch-yellow-cell">
                  <h3>Pre-insert filtering &amp; PII redaction</h3>
                  <p>
                    Drop noisy 200 OK traffic before paying for ClickHouse disk or network, and scrub emails, Bearer tokens, and API keys in-place prior to RowBinary encoding.
                  </p>
                </div>
                <div className="ch-yellow-cell">
                  <h3>Atomic checkpoints &amp; durable DLQ</h3>
                  <p>
                    File-tail checkpoints advance only after ClickHouse returns HTTP 200. Failed batches spill to <code>.dlq</code> files for lossless replay via <code>chvein dlq-replay</code>.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Architecture */}
        <section id="architecture" className="ch-section alt">
          <div className="ch-container">
            <div className="ch-section-head">
              <div>
                <h2 className="ch-h2">Architecture</h2>
                <p className="ch-lead">
                  Each <code>SO_REUSEPORT</code> shard runs gzip inflation, protobuf/JSON decoding, filtering, PII redaction, and RowBinary encoding completely off the shared mutex. Full batches dispatch immediately over a bounded channel to 4 concurrent ClickHouse HTTP flushers.
                </p>
              </div>
            </div>
            <ArchitectureDiagram />
          </div>
        </section>

        {/* Quickstart */}
        <section id="quickstart" className="ch-section">
          <div className="ch-container">
            <div className="ch-section-head">
              <div>
                <h2 className="ch-h2">Quickstart</h2>
                <p className="ch-lead">
                  Run with Docker Compose (including optional HyperDX UI), standalone binary, Kubernetes DaemonSet (<code>deploy/k8s-daemonset.yaml</code>), or systemd (<code>deploy/chvein.service</code>).
                </p>
              </div>
              <div className="ch-tabs" role="tablist" aria-label="Quickstart tabs">
                {(Object.keys(QUICKSTART) as QuickstartTab[]).map((k) => (
                  <button
                    key={k}
                    type="button"
                    role="tab"
                    aria-selected={qsTab === k}
                    className={`ch-tab ${qsTab === k ? 'active' : ''}`}
                    onClick={() => setQsTab(k)}
                  >
                    {QUICKSTART[k].label}
                  </button>
                ))}
              </div>
            </div>

            <CodeBlock language={snippet.lang} showLineNumbers>
              {snippet.code}
            </CodeBlock>
          </div>
        </section>

        {/* Reference */}
        <section id="reference" className="ch-section alt">
          <div className="ch-container">
            <div className="ch-section-head">
              <div>
                <h2 className="ch-h2">CLI &amp; Prometheus metrics</h2>
                <p className="ch-lead">
                  Fail-fast TOML configuration (<code>deploy/chvein.toml.example</code>) with <code>CHVEIN_*</code> environment overrides, Kubernetes probes on <code>/healthz</code> &amp; <code>/readyz</code>, and Prometheus exposition on <code>GET /metrics</code>.
                </p>
              </div>
            </div>

            <div className="ch-two-col">
              <div>
                <h3 className="ch-h3" style={{ marginBottom: 16 }}>Subcommands</h3>
                <div className="ch-table-wrap">
                  <table className="ch-table">
                    <thead>
                      <tr>
                        <th>Command</th>
                        <th>Purpose</th>
                      </tr>
                    </thead>
                    <tbody>
                      {CLI_COMMANDS.map((c) => (
                        <tr key={c.cmd}>
                          <td style={{ fontFamily: 'var(--ch-font-mono)', fontSize: 12.5, color: 'var(--ch-yellow)', whiteSpace: 'nowrap' }}>
                            {c.cmd}
                          </td>
                          <td>{c.desc}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <div>
                <h3 className="ch-h3" style={{ marginBottom: 16 }}>Prometheus /metrics</h3>
                <div className="ch-table-wrap">
                  <table className="ch-table">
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
                          <td style={{ fontFamily: 'var(--ch-font-mono)', fontSize: 12, color: '#ffffff' }}>{m.name}</td>
                          <td style={{ fontFamily: 'var(--ch-font-mono)', fontSize: 12, color: 'var(--ch-text-muted)' }}>{m.type}</td>
                          <td style={{ fontSize: 13 }}>{m.desc}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* When to use / When not + Caveats */}
        <section id="caveats" className="ch-section">
          <div className="ch-container">
            <div className="ch-section-head">
              <div>
                <h2 className="ch-h2">When to use chvein — and honest caveats</h2>
              </div>
            </div>

            <div className="ch-two-col">
              <div>
                <h3 className="ch-h3">Use chvein when</h3>
                <ul className="ch-list">
                  <li>
                    <strong>You ship OTLP/HTTP or NDJSON logs into ClickHouse / ClickStack (HyperDX)</strong> and want native <code>RowBinary + LZ4</code> throughput without a JVM or Go GC heap.
                  </li>
                  <li>
                    <strong>Memory footprint matters</strong> — dense Kubernetes DaemonSets or edge hosts where 23–190 MiB RSS vs 265–1,444 MiB materially cuts node spend.
                  </li>
                  <li>
                    <strong>You filter noise and redact PII before ClickHouse</strong> rather than paying to store and scrub it downstream.
                  </li>
                </ul>
              </div>

              <div>
                <h3 className="ch-h3" style={{ color: 'var(--ch-text-secondary)' }}>Do not use chvein when</h3>
                <ul className="ch-list muted">
                  <li>
                    <strong>You need 50+ sources and sinks</strong> (Kafka, S3, Datadog, Splunk, Prometheus remote-write, traces &amp; metrics). Use Vector or OpenTelemetry Collector.
                  </li>
                  <li>
                    <strong>You strictly require OTLP/gRPC (<code>:4317</code>)</strong> and cannot configure SDKs to use <code>http/protobuf</code> on <code>:4318</code>.
                  </li>
                  <li>
                    <strong>You need native in-process TLS / mTLS</strong> without a sidecar or reverse proxy (Envoy, Caddy, nginx, WireGuard).
                  </li>
                </ul>
              </div>
            </div>

            <div className="ch-caveats">
              <div className="ch-caveat">
                <h4>No OTLP/gRPC (:4317) yet</h4>
                <p>
                  <code>chvein serve</code> implements OTLP/HTTP protobuf &amp; JSON on <code>:4318/v1/logs</code>. Set <code>OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf</code> in your OTel SDKs.
                </p>
              </div>
              <div className="ch-caveat">
                <h4>Plain HTTP only (no native TLS)</h4>
                <p>
                  Blood <code>0.0.28</code>&apos;s TLS package is unaudited, so <code>chvein</code> rejects <code>https://</code> ClickHouse endpoints at startup (exit code 2) rather than silently downgrading. Terminate TLS in a local proxy or mesh.
                </p>
              </div>
              <div className="ch-caveat">
                <h4>At-least-once delivery &amp; file rotation</h4>
                <p>
                  Checkpoints advance atomically after ClickHouse commits. chvein stores each file&apos;s inode and device ID and starts again from the beginning when either changes or the file is truncated (its size becomes smaller than the saved offset).
                </p>
              </div>
              <div className="ch-caveat">
                <h4>Blood 0.0.28 pre-alpha toolchain</h4>
                <p>
                  Pin Blood <code>0.0.28</code> in CI when building from source. 32 unit/fuzz tests, a live ClickHouse smoke suite, and 6 E2E integration tests run on every commit.
                </p>
              </div>
            </div>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="ch-footer">
        <div className="ch-container">
          <div className="ch-footer-grid">
            <div>
              <div className="ch-brand" style={{ marginBottom: 12 }}>
                <BrandMark />
                <span>chvein</span>
              </div>
              <p style={{ margin: 0, maxWidth: '38ch', lineHeight: 1.6 }}>
                2.6 MiB, zero-GC OTLP/HTTP and NDJSON log gateway for ClickHouse and ClickStack, written in Blood.
              </p>
            </div>

            <div className="ch-footer-col">
              <h4>Product</h4>
              <ul>
                <li><a href="#benchmarks">Benchmarks</a></li>
                <li><a href="#architecture">Architecture</a></li>
                <li><a href="#quickstart">Quickstart</a></li>
                <li><a href="#caveats">Known gaps</a></li>
              </ul>
            </div>

            <div className="ch-footer-col">
              <h4>Documentation</h4>
              <ul>
                <li><a href={`${REPO_URL}/blob/main/README.md`} target="_blank" rel="noreferrer">README</a></li>
                <li><a href={`${REPO_URL}/blob/main/bench/RESULTS.md`} target="_blank" rel="noreferrer">RESULTS.md</a></li>
                <li><a href={`${REPO_URL}/blob/main/deploy/chvein.toml.example`} target="_blank" rel="noreferrer">chvein.toml.example</a></li>
                <li><a href={`${REPO_URL}/blob/main/CONTRIBUTING.md`} target="_blank" rel="noreferrer">Contributing &amp; CI</a></li>
              </ul>
            </div>

            <div className="ch-footer-col">
              <h4>Project</h4>
              <ul>
                <li><a href={REPO_URL} target="_blank" rel="noreferrer">GitHub Repository</a></li>
                <li><a href={`${REPO_URL}/actions`} target="_blank" rel="noreferrer">CI Status</a></li>
                <li><a href={BLOOD_URL} target="_blank" rel="noreferrer">Blood Language</a></li>
                <li><a href={`${REPO_URL}/blob/main/LICENSE`} target="_blank" rel="noreferrer">MIT License</a></li>
              </ul>
            </div>
          </div>

          <div className="ch-footer-bottom">
            <span>MIT License · Built by Aryan Inguz</span>
            <span>Independent open-source project. Not affiliated with ClickHouse, Inc.</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
