import { useState } from 'react';
import { NDJSON, OTLP, PROVENANCE, type BenchRow } from '../data/benchmarks.generated';

const WORKLOADS = {
  otlp: { label: 'OpenTelemetry over HTTP', rows: OTLP, note: 'Protobuf and gzip from eight senders, into the 16-column otel_logs table. chvein masks secrets, the Collector passes logs through.' },
  ndjson: { label: 'JSON log file', rows: NDJSON, note: 'Read a file, keep about 57% of the lines, mask an e-mail field, insert into an 11-column table.' },
};
const METRICS = {
  cpu: { label: 'CPU time', better: 'Less is better', get: (r: BenchRow) => r.cpuSec, show: (r: BenchRow) => `${r.cpuSec.toFixed(2)} s` },
  memory: { label: 'Peak memory', better: 'Less is better', get: (r: BenchRow) => r.peakRssMib, show: (r: BenchRow) => `${Math.round(r.peakRssMib).toLocaleString('en')} MiB` },
  wall: { label: 'Wall time', better: 'Less is better. Includes startup and batch timers', get: (r: BenchRow) => r.medianMs, show: (r: BenchRow) => `${Math.round(r.medianMs).toLocaleString('en')} ms` },
};

function Choice<T extends string>({ label, options, value, onChange }: { label: string; options: [T, string][]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="choice" role="group" aria-label={label}>
      {options.map(([key, text]) => (
        <button key={key} type="button" aria-pressed={key === value} onClick={() => onChange(key)}>{text}</button>
      ))}
    </div>
  );
}

export function Benchmarks() {
  const [workload, setWorkload] = useState<keyof typeof WORKLOADS>('otlp');
  const [metric, setMetric] = useState<keyof typeof METRICS>('cpu');
  const [size, setSize] = useState('1M');

  const { rows: all, note } = WORKLOADS[workload];
  const sizes = [...new Set(all.map((r) => r.size))];
  const shownSize = sizes.includes(size) ? size : '1M';
  const rows = all.filter((r) => r.size === shownSize);
  const m = METRICS[metric];
  const top = Math.max(...rows.map(m.get));

  return (
    <div className="bench">
      <Choice label="Workload" value={workload} onChange={setWorkload}
        options={Object.entries(WORKLOADS).map(([k, w]) => [k as keyof typeof WORKLOADS, w.label])} />
      <p className="muted">{note}</p>
      <div className="bench-controls">
        <Choice label="Metric" value={metric} onChange={setMetric}
          options={Object.entries(METRICS).map(([k, x]) => [k as keyof typeof METRICS, x.label])} />
        <Choice label="Number of logs" value={shownSize} onChange={setSize} options={sizes.map((s) => [s, s])} />
      </div>

      <p className="bench-title" aria-live="polite">{m.label} for {shownSize} logs. <span className="muted">{m.better}.</span></p>
      <ul className="bars">
        {rows.map((r) => (
          <li key={r.name} className={r.kind === 'chvein' ? 'ours' : ''}>
            <span className="bar-name">{r.name}{r.allRows && '†'}</span>
            <span className="bar-value">{m.show(r)}</span>
            <span className="bar" style={{ width: `${Math.max(0.6, (m.get(r) / top) * 100)}%` }} aria-hidden="true" />
          </li>
        ))}
      </ul>

      <details>
        <summary>All numbers for this run</summary>
        <div className="table" tabIndex={0} role="region" aria-label="Benchmark numbers">
          <table>
            <thead>
              <tr><th>{shownSize} logs</th><th className="right">CPU time</th><th className="right">Peak memory</th><th className="right">Sustained rows/s</th><th className="right">Wall time</th><th className="right">Rows stored</th></tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.name}>
                  <td>{r.name}{r.allRows && '†'}</td>
                  <td className="right">{METRICS.cpu.show(r)}</td>
                  <td className="right">{METRICS.memory.show(r)}</td>
                  <td className="right">{r.sustained?.toLocaleString('en') ?? 'n/a'}</td>
                  <td className="right">{METRICS.wall.show(r)}</td>
                  <td className="right">{r.verified.toLocaleString('en')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
      {rows.some((r) => r.allRows) && <p className="muted small">† Ran without filter and masking in this run, so it stored every row.</p>}
      <p className="muted small">{PROVENANCE}</p>
    </div>
  );
}
