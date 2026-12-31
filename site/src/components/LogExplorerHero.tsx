import React, { useEffect, useMemo, useState } from 'react';
import { Badge } from '@clickhouse/click-ui';

interface StreamRow {
  id: number;
  ts: string;
  severity: 'ERROR' | 'WARN' | 'INFO';
  sevNum: number;
  service: string;
  status: number;
  latencyMs: number;
  traceId: string;
  bodyParts: Array<{ text: string; redacted?: boolean }>;
  redacted: boolean;
  dropped: boolean;
}

const TEMPLATES: Omit<StreamRow, 'id' | 'ts'>[] = [
  {
    severity: 'ERROR',
    sevNum: 17,
    service: 'checkout-svc',
    status: 502,
    latencyMs: 842,
    traceId: '0102030405060708',
    bodyParts: [
      { text: 'upstream gateway timeout for ' },
      { text: '[REDACTED]', redacted: true },
      { text: ' auth=' },
      { text: '[REDACTED]', redacted: true },
    ],
    redacted: true,
    dropped: false,
  },
  {
    severity: 'WARN',
    sevNum: 13,
    service: 'payments-api',
    status: 429,
    latencyMs: 614,
    traceId: '090a0b0c0d0e0f10',
    bodyParts: [
      { text: 'rate limit exceeded on /v2/charge key=' },
      { text: '[REDACTED]', redacted: true },
    ],
    redacted: true,
    dropped: false,
  },
  {
    severity: 'INFO',
    sevNum: 9,
    service: 'api-gateway',
    status: 200,
    latencyMs: 14,
    traceId: '1112131415161718',
    bodyParts: [{ text: 'GET /healthz 200 OK (dropped by filter: status<400, latency<500ms)' }],
    redacted: false,
    dropped: true,
  },
  {
    severity: 'ERROR',
    sevNum: 17,
    service: 'auth-svc',
    status: 500,
    latencyMs: 531,
    traceId: '191a1b1c1d1e1f20',
    bodyParts: [
      { text: 'token verification failed user_email=' },
      { text: '[REDACTED]', redacted: true },
      { text: ' region=ap-south-1' },
    ],
    redacted: true,
    dropped: false,
  },
  {
    severity: 'WARN',
    sevNum: 13,
    service: 'checkout-svc',
    status: 200,
    latencyMs: 718,
    traceId: '2122232425262728',
    bodyParts: [{ text: 'slow query on inventory lock: 718ms (kept: latency>=500ms)' }],
    redacted: false,
    dropped: false,
  },
  {
    severity: 'INFO',
    sevNum: 9,
    service: 'api-gateway',
    status: 200,
    latencyMs: 8,
    traceId: '292a2b2c2d2e2f30',
    bodyParts: [{ text: 'GET /v1/catalog 200 OK (dropped by filter: noise)' }],
    redacted: false,
    dropped: true,
  },
  {
    severity: 'ERROR',
    sevNum: 17,
    service: 'payments-api',
    status: 503,
    latencyMs: 1120,
    traceId: '3132333435363738',
    bodyParts: [
      { text: 'card processor 503 card_number=' },
      { text: '[REDACTED]', redacted: true },
      { text: ' retry=2' },
    ],
    redacted: true,
    dropped: false,
  },
];

function fmtTs(offsetMs: number): string {
  const d = new Date(1767170400000 + offsetMs);
  const hh = String(d.getUTCHours()).padStart(2, '0');
  const mm = String(d.getUTCMinutes()).padStart(2, '0');
  const ss = String(d.getUTCSeconds()).padStart(2, '0');
  const ms = String(d.getUTCMilliseconds()).padStart(3, '0');
  return `2026-12-31 ${hh}:${mm}:${ss}.${ms}`;
}

type FilterMode = 'ALL' | 'ERROR' | 'WARN' | 'REDACTED' | 'DROPPED';

export const LogExplorerHero: React.FC = () => {
  const [paused, setPaused] = useState(false);
  const [filterMode, setFilterMode] = useState<FilterMode>('ALL');
  const [search, setSearch] = useState('');
  const [tick, setTick] = useState(7);

  const [rows, setRows] = useState<StreamRow[]>(() =>
    TEMPLATES.slice(0, 6).map((t, i) => ({
      ...t,
      id: 6 - i,
      ts: fmtTs((6 - i) * 147),
    }))
  );

  useEffect(() => {
    if (paused) return;
    const id = window.setInterval(() => {
      setTick((prev) => {
        const next = prev + 1;
        const tpl = TEMPLATES[next % TEMPLATES.length];
        setRows((cur) => [
          { ...tpl, id: next, ts: fmtTs(next * 147) },
          ...cur.slice(0, 6),
        ]);
        return next;
      });
    }, 1500);
    return () => window.clearInterval(id);
  }, [paused]);

  const visibleRows = useMemo(() => {
    const q = search.trim().toLowerCase();
    return rows.filter((r) => {
      if (filterMode === 'ERROR' && r.severity !== 'ERROR') return false;
      if (filterMode === 'WARN' && r.severity !== 'WARN') return false;
      if (filterMode === 'REDACTED' && !r.redacted) return false;
      if (filterMode === 'DROPPED' && !r.dropped) return false;
      if (q) {
        const hay = `${r.service} ${r.severity} ${r.status} ${r.bodyParts.map((p) => p.text).join('')}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [rows, filterMode, search]);

  const rowsIn = 1000000 + tick * 1000;
  const rowsOut = Math.round(rowsIn * 0.5674);
  const rowsDropped = rowsIn - rowsOut;

  const badgeState = (sev: StreamRow['severity']) => {
    if (sev === 'ERROR') return 'danger' as const;
    if (sev === 'WARN') return 'warning' as const;
    return 'neutral' as const;
  };

  return (
    <div className="explorer-shell" aria-label="vein serve ClickStack otel_logs ingest preview">
      <div className="explorer-toolbar">
        <div className="explorer-query">
          <span className="explorer-query-prefix">otel_logs</span>
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter stream (e.g. checkout-svc, 502, REDACTED)..."
            aria-label="Filter simulated log stream"
          />
        </div>
        <div className="explorer-filters">
          {(['ALL', 'ERROR', 'WARN', 'REDACTED', 'DROPPED'] as FilterMode[]).map((m) => (
            <button
              key={m}
              type="button"
              className={`pill-btn ${filterMode === m ? 'active' : ''}`}
              onClick={() => setFilterMode(m)}
            >
              {m}
            </button>
          ))}
          <button
            type="button"
            className="pill-btn"
            onClick={() => setPaused((p) => !p)}
            aria-pressed={paused}
          >
            {paused ? 'Resume' : 'Pause'}
          </button>
        </div>
      </div>

      <div className="explorer-metrics-bar">
        <div className="explorer-metrics-group">
          <span>
            endpoint: <strong>:4318/v1/logs</strong> (SO_REUSEPORT ×8)
          </span>
          <span>
            wire: <strong className="yellow">RowBinary + LZ4</strong>
          </span>
          <span>
            rows_in: <strong>{rowsIn.toLocaleString()}</strong>
          </span>
          <span>
            rows_out: <strong>{rowsOut.toLocaleString()}</strong>
          </span>
          <span>
            dropped: <strong>{rowsDropped.toLocaleString()}</strong>
          </span>
        </div>
        <span>
          schema: <strong>ClickStack 16-col</strong>
        </span>
      </div>

      <div className="explorer-table-wrap">
        <table className="explorer-table">
          <thead>
            <tr>
              <th>Timestamp (DateTime64(9))</th>
              <th>Severity</th>
              <th>ServiceName</th>
              <th>Status</th>
              <th>Body (PII Redacted Pre-Insert)</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {visibleRows.map((row) => (
              <tr key={row.id} className={row.dropped ? 'row-dropped' : ''}>
                <td style={{ color: '#929ca9' }}>{row.ts}</td>
                <td>
                  <Badge text={row.severity} state={badgeState(row.severity)} size="sm" />
                </td>
                <td style={{ color: '#eaedf1', fontWeight: 500 }}>{row.service}</td>
                <td style={{ color: row.status >= 500 ? '#f87171' : row.status >= 400 ? '#fbbf24' : '#929ca9' }}>
                  {row.status} · {row.latencyMs}ms
                </td>
                <td className="explorer-body-cell">
                  {row.bodyParts.map((part, idx) =>
                    part.redacted ? (
                      <span key={idx} className="redact-chip">
                        {part.text}
                      </span>
                    ) : (
                      <React.Fragment key={idx}>{part.text}</React.Fragment>
                    )
                  )}
                </td>
                <td>
                  {row.dropped ? (
                    <Badge text="DROPPED" state="neutral" size="sm" />
                  ) : (
                    <Badge text="ROWBINARY" state="success" size="sm" />
                  )}
                </td>
              </tr>
            ))}
            {visibleRows.length === 0 && (
              <tr>
                <td colSpan={6} style={{ textAlign: 'center', color: '#687280', padding: '20px' }}>
                  No rows match current filter.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};
