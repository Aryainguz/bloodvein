import React from 'react';
import { BINARY_SIZES, OTLP_BENCHMARKS, WORKER_SCALING } from '../data/benchmarks';

export const OtlpComparisonCharts: React.FC<{ scale: '100k' | '1M' }> = ({ scale }) => {
  const rows = OTLP_BENCHMARKS.filter((r) => r.scale === scale);
  const maxRps = Math.max(...rows.map((r) => r.rowsPerSec));
  const maxCpu = Math.max(...rows.map((r) => r.cpuSec));
  const maxRss = Math.max(...rows.map((r) => r.peakRssMib));

  const renderGroup = (
    title: string,
    sub: string,
    getVal: (r: (typeof rows)[number]) => number,
    maxVal: number,
    fmt: (v: number) => string
  ) => (
    <div className="ch-chart-block">
      <h4>{title}</h4>
      <p>{sub}</p>
      {rows.map((r, i) => {
        const val = getVal(r);
        const pct = Math.max(3, (val / maxVal) * 100);
        return (
          <div className="ch-bar-row" key={r.collector}>
            <div className="ch-bar-meta">
              <span style={{ color: r.isChvein ? '#ffffff' : '#9a9a9a', fontWeight: r.isChvein ? 500 : 400 }}>
                {r.shortName}
                {r.footnote ? '†' : ''}
              </span>
              <span className="ch-bar-val" style={{ color: r.isChvein && i === 0 ? '#FAFF69' : r.isChvein ? '#ffffff' : '#9a9a9a' }}>
                {fmt(val)}
              </span>
            </div>
            <div className="ch-bar-track">
              <div
                className="ch-bar-fill"
                style={{
                  width: `${pct.toFixed(1)}%`,
                  background: r.isChvein ? (i === 0 ? '#FAFF69' : '#c4c952') : '#454545',
                }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );

  return (
    <div className="ch-chart-grid-3">
      {renderGroup(
        `Throughput (${scale} OTLP)`,
        'Higher is better — rows/sec committed',
        (r) => r.rowsPerSec,
        maxRps,
        (v) => `${(v / 1000).toFixed(0)}k / s`
      )}
      {renderGroup(
        'Total CPU time',
        'Lower is better — user + sys seconds',
        (r) => r.cpuSec,
        maxCpu,
        (v) => `${v.toFixed(2)} s`
      )}
      {renderGroup(
        'Peak memory (RSS)',
        'Lower is better — resident MiB',
        (r) => r.peakRssMib,
        maxRss,
        (v) => `${v.toFixed(1)} MiB`
      )}
    </div>
  );
};

export const WorkerScalingChart: React.FC = () => {
  const dry = WORKER_SCALING.filter((r) => r.mode === 'dry-run');
  const live = WORKER_SCALING.filter((r) => r.mode === 'live-ch');
  const xs = [1, 2, 4, 8];
  const xPos = (idx: number) => 48 + idx * 136;
  const yPos = (rps: number) => 168 - (rps / 3400000) * 140;
  const poly = (arr: typeof dry) => arr.map((r, i) => `${xPos(i)},${yPos(r.rowsPerSec).toFixed(1)}`).join(' ');

  return (
    <div className="ch-chart-block">
      <h4>Multi-core scaling (--workers 1, 2, 4, 8)</h4>
      <p>1M NDJSON (208.23 MiB), RowBinary + LZ4, 100k batch, 3-run median</p>
      <svg viewBox="0 0 520 198" width="100%" role="img" aria-label="Worker scaling throughput chart" style={{ display: 'block' }}>
        {[0, 1000000, 2000000, 3000000].map((v) => {
          const y = yPos(v);
          return (
            <g key={v}>
              <line x1="44" y1={y} x2="500" y2={y} stroke="rgba(255,255,255,0.08)" />
              <text x="38" y={y + 4} textAnchor="end" fill="#7a7a7a" fontSize="11" fontFamily="JetBrains Mono, monospace">
                {v === 0 ? '0' : `${v / 1000000}M`}
              </text>
            </g>
          );
        })}

        <polyline fill="none" stroke="#8a8a8a" strokeWidth="2" strokeDasharray="4 4" points={poly(dry)} />
        <polyline fill="none" stroke="#FAFF69" strokeWidth="2.5" points={poly(live)} />

        {dry.map((r, i) => (
          <g key={`d-${r.workers}`}>
            <circle cx={xPos(i)} cy={yPos(r.rowsPerSec)} r="3.5" fill="#b3b3b3" />
            <text x={xPos(i)} y={yPos(r.rowsPerSec) - 10} textAnchor="middle" fill="#b3b3b3" fontSize="11" fontFamily="JetBrains Mono, monospace">
              {(r.rowsPerSec / 1000000).toFixed(2)}M
            </text>
          </g>
        ))}

        {live.map((r, i) => (
          <g key={`l-${r.workers}`}>
            <circle cx={xPos(i)} cy={yPos(r.rowsPerSec)} r="4" fill="#FAFF69" />
            <text x={xPos(i)} y={yPos(r.rowsPerSec) + 18} textAnchor="middle" fill="#FAFF69" fontSize="11" fontFamily="JetBrains Mono, monospace" fontWeight="600">
              {(r.rowsPerSec / 1000000).toFixed(2)}M ({r.speedup.toFixed(2)}×)
            </text>
          </g>
        ))}

        {xs.map((w, i) => (
          <text key={w} x={xPos(i)} y="192" textAnchor="middle" fill="#7a7a7a" fontSize="11.5" fontFamily="JetBrains Mono, monospace">
            w={w}
          </text>
        ))}

        <g transform="translate(270, 10)">
          <line x1="0" y1="4" x2="14" y2="4" stroke="#8a8a8a" strokeWidth="2" strokeDasharray="3 3" />
          <text x="20" y="8" fill="#b3b3b3" fontSize="11" fontFamily="Inter, sans-serif">Dry-run</text>
          <line x1="86" y1="4" x2="100" y2="4" stroke="#FAFF69" strokeWidth="2.5" />
          <text x="106" y="8" fill="#ffffff" fontSize="11" fontFamily="Inter, sans-serif">Live ClickHouse</text>
        </g>
      </svg>
    </div>
  );
};

export const BinarySizeChart: React.FC = () => {
  const maxLog = Math.log10(400 + 1);
  return (
    <div className="ch-chart-block">
      <h4>Release binary footprint (log scale)</h4>
      <p>Stripped Linux x86-64 release binaries in MiB</p>
      {BINARY_SIZES.map((b) => {
        const pct = Math.max(4, (Math.log10(b.sizeMib + 1) / maxLog) * 100);
        return (
          <div className="ch-bar-row" key={b.name} style={{ marginBottom: 11 }}>
            <div className="ch-bar-meta">
              <span style={{ color: b.isChvein ? '#ffffff' : '#9a9a9a', fontWeight: b.isChvein ? 500 : 400 }}>{b.name}</span>
              <span className="ch-bar-val" style={{ color: b.isChvein ? '#FAFF69' : '#9a9a9a' }}>
                {b.sizeMib.toFixed(2)} MiB
              </span>
            </div>
            <div className="ch-bar-track" style={{ height: 6 }}>
              <div
                className="ch-bar-fill"
                style={{ width: `${pct.toFixed(1)}%`, background: b.isChvein ? '#FAFF69' : '#454545' }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
};
