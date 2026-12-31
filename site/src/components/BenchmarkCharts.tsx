import React from 'react';
import { BINARY_SIZES, OTLP_BENCHMARKS, WORKER_SCALING } from '../data/benchmarks';

export const OtlpComparisonCharts: React.FC<{ scale: '100k' | '1M' }> = ({ scale }) => {
  const rows = OTLP_BENCHMARKS.filter((r) => r.scale === scale);
  const maxRps = Math.max(...rows.map((r) => r.rowsPerSec));
  const maxCpu = Math.max(...rows.map((r) => r.cpuSec));
  const maxRss = Math.max(...rows.map((r) => r.peakRssMib));

  const renderBars = (
    title: string,
    subtitle: string,
    getVal: (r: (typeof rows)[number]) => number,
    maxVal: number,
    fmt: (v: number) => string,
    lowerIsBetter = false
  ) => (
    <div className="chart-card">
      <h4 className="chart-title">{title}</h4>
      <p className="chart-sub">{subtitle}</p>
      <svg
        viewBox="0 0 360 124"
        width="100%"
        height="124"
        role="img"
        aria-label={title}
        style={{ display: 'block', overflow: 'visible' }}
      >
        {rows.map((r, i) => {
          const val = getVal(r);
          const pct = Math.max(4, (val / maxVal) * 208);
          const y = i * 40 + 4;
          const barColor = r.isVein ? (i === 0 ? '#FAFF69' : '#c9ce56') : '#4b5563';
          return (
            <g key={r.collector} transform={`translate(0, ${y})`}>
              <text
                x="0"
                y="11"
                fill={r.isVein ? '#eaedf1' : '#929ca9'}
                fontSize="11"
                fontFamily="JetBrains Mono, monospace"
                fontWeight={r.isVein ? '600' : '400'}
              >
                {r.shortName}
                {r.footnote ? '†' : ''}
              </text>
              <rect x="0" y="17" width="208" height="12" rx="3" fill="#1a1f27" />
              <rect x="0" y="17" width={pct} height="12" rx="3" fill={barColor} />
              <text
                x="220"
                y="27"
                fill={r.isVein ? (lowerIsBetter || i === 0 ? '#FAFF69' : '#eaedf1') : '#929ca9'}
                fontSize="11.5"
                fontFamily="JetBrains Mono, monospace"
                fontWeight={r.isVein ? '600' : '400'}
              >
                {fmt(val)}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );

  return (
    <div className="grid-3" style={{ marginBottom: 16 }}>
      {renderBars(
        `Throughput (${scale} OTLP protobuf)`,
        'Higher is better — rows/sec committed to ClickHouse',
        (r) => r.rowsPerSec,
        maxRps,
        (v) => `${Math.round(v / 1000).toLocaleString()}k/s`
      )}
      {renderBars(
        'Total CPU Time',
        'Lower is better — user + sys CPU seconds',
        (r) => r.cpuSec,
        maxCpu,
        (v) => `${v.toFixed(2)} s`,
        true
      )}
      {renderBars(
        'Peak Memory (RSS)',
        'Lower is better — resident MiB',
        (r) => r.peakRssMib,
        maxRss,
        (v) => `${v.toFixed(1)} MiB`,
        true
      )}
    </div>
  );
};

export const WorkerScalingChart: React.FC = () => {
  const dry = WORKER_SCALING.filter((r) => r.mode === 'dry-run');
  const live = WORKER_SCALING.filter((r) => r.mode === 'live-ch');
  const xs = [1, 2, 4, 8];
  const xPos = (idx: number) => 56 + idx * 132;
  const yPos = (rps: number) => 172 - (rps / 3400000) * 144;

  const poly = (arr: typeof dry) => arr.map((r, i) => `${xPos(i)},${yPos(r.rowsPerSec).toFixed(1)}`).join(' ');

  return (
    <div className="chart-card">
      <h4 className="chart-title">Multi-Core Scaling (--workers 1, 2, 4, 8)</h4>
      <p className="chart-sub">1M NDJSON (208.23 MiB), RowBinary+LZ4, 100k batch — 3-run median</p>
      <svg viewBox="0 0 530 205" width="100%" role="img" aria-label="Worker scaling throughput chart" style={{ display: 'block' }}>
        {[0, 1000000, 2000000, 3000000].map((v) => {
          const y = yPos(v);
          return (
            <g key={v}>
              <line x1="50" y1={y} x2="510" y2={y} stroke="#252b34" strokeDasharray="3 3" />
              <text x="44" y={y + 4} textAnchor="end" fill="#687280" fontSize="10.5" fontFamily="JetBrains Mono, monospace">
                {v === 0 ? '0' : `${v / 1000000}M`}
              </text>
            </g>
          );
        })}

        <polyline fill="none" stroke="#60a5fa" strokeWidth="2.2" points={poly(dry)} />
        <polyline fill="none" stroke="#FAFF69" strokeWidth="2.5" points={poly(live)} />

        {dry.map((r, i) => (
          <g key={`d-${r.workers}`}>
            <circle cx={xPos(i)} cy={yPos(r.rowsPerSec)} r="4" fill="#60a5fa" />
            <text
              x={xPos(i)}
              y={yPos(r.rowsPerSec) - 9}
              textAnchor="middle"
              fill="#93c5fd"
              fontSize="10.5"
              fontFamily="JetBrains Mono, monospace"
            >
              {(r.rowsPerSec / 1000000).toFixed(2)}M
            </text>
          </g>
        ))}

        {live.map((r, i) => (
          <g key={`l-${r.workers}`}>
            <circle cx={xPos(i)} cy={yPos(r.rowsPerSec)} r="4.2" fill="#FAFF69" />
            <text
              x={xPos(i)}
              y={yPos(r.rowsPerSec) + 17}
              textAnchor="middle"
              fill="#FAFF69"
              fontSize="10.5"
              fontFamily="JetBrains Mono, monospace"
              fontWeight="600"
            >
              {(r.rowsPerSec / 1000000).toFixed(2)}M ({r.speedup.toFixed(2)}x)
            </text>
          </g>
        ))}

        {xs.map((w, i) => (
          <text
            key={w}
            x={xPos(i)}
            y="196"
            textAnchor="middle"
            fill="#929ca9"
            fontSize="11"
            fontFamily="JetBrains Mono, monospace"
          >
            w={w}
          </text>
        ))}

        <g transform="translate(275, 10)">
          <rect x="0" y="0" width="10" height="3" fill="#60a5fa" />
          <text x="15" y="5" fill="#929ca9" fontSize="10.5" fontFamily="JetBrains Mono, monospace">
            Dry-run
          </text>
          <rect x="85" y="0" width="10" height="3" fill="#FAFF69" />
          <text x="100" y="5" fill="#eaedf1" fontSize="10.5" fontFamily="JetBrains Mono, monospace">
            Live ClickHouse
          </text>
        </g>
      </svg>
    </div>
  );
};

export const BinarySizeChart: React.FC = () => {
  // Log10 scale so 1.93 MiB vs 390.8 MiB is honestly legible without hiding small binaries
  const maxLog = Math.log10(400 + 1);
  return (
    <div className="chart-card">
      <h4 className="chart-title">Release Binary Footprint (Log Scale, MiB)</h4>
      <p className="chart-sub">Stripped x86-64 release binaries — smaller = faster DaemonSet pull & cold start</p>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 9 }}>
        {BINARY_SIZES.map((b) => {
          const pct = Math.max(4, (Math.log10(b.sizeMib + 1) / maxLog) * 100);
          return (
            <div key={b.name}>
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  fontSize: 11.5,
                  fontFamily: 'JetBrains Mono, monospace',
                  marginBottom: 3,
                }}
              >
                <span style={{ color: b.isVein ? '#eaedf1' : '#929ca9', fontWeight: b.isVein ? 600 : 400 }}>
                  {b.name}
                </span>
                <span style={{ color: b.isVein ? '#FAFF69' : '#929ca9', fontWeight: b.isVein ? 600 : 400 }}>
                  {b.sizeMib.toFixed(2)} MiB
                </span>
              </div>
              <div style={{ height: 7, background: '#1a1f27', borderRadius: 3, overflow: 'hidden' }}>
                <div
                  style={{
                    width: `${pct.toFixed(1)}%`,
                    height: '100%',
                    background: b.isVein ? '#FAFF69' : '#4b5563',
                    borderRadius: 3,
                  }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
