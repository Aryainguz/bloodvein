import React from 'react';

export const ArchitectureDiagram: React.FC = () => (
  <div className="data-panel" style={{ padding: 20 }}>
    <svg
      viewBox="0 0 1120 300"
      width="100%"
      role="img"
      aria-label="vein sharded multi-core ingest and 4-way pipelined ClickHouse architecture diagram"
      style={{ display: 'block', minWidth: 680 }}
    >
      <defs>
        <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#687280" />
        </marker>
        <marker id="arrow-y" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#FAFF69" />
        </marker>
      </defs>

      {/* Sources */}
      <g transform="translate(12, 24)">
        <rect width="205" height="96" rx="7" fill="#161a20" stroke="#323a46" />
        <text x="14" y="24" fill="#FAFF69" fontSize="11" fontFamily="JetBrains Mono, monospace" fontWeight="600">
          OTLP/HTTP :4318/v1/logs
        </text>
        <text x="14" y="46" fill="#eaedf1" fontSize="12" fontFamily="Inter, sans-serif" fontWeight="600">
          Protobuf & JSON (+ gzip)
        </text>
        <text x="14" y="66" fill="#929ca9" fontSize="11" fontFamily="JetBrains Mono, monospace">
          gzip-bomb cap: 16 MiB
        </text>
        <text x="14" y="83" fill="#929ca9" fontSize="11" fontFamily="JetBrains Mono, monospace">
          /healthz · /readyz · /metrics
        </text>
      </g>

      <g transform="translate(12, 168)">
        <rect width="205" height="96" rx="7" fill="#161a20" stroke="#323a46" />
        <text x="14" y="24" fill="#60a5fa" fontSize="11" fontFamily="JetBrains Mono, monospace" fontWeight="600">
          NDJSON LIVE TAIL / CLI
        </text>
        <text x="14" y="46" fill="#eaedf1" fontSize="12" fontFamily="Inter, sans-serif" fontWeight="600">
          Files, Rotation & stdin
        </text>
        <text x="14" y="66" fill="#929ca9" fontSize="11" fontFamily="JetBrains Mono, monospace">
          --workers N byte-range split
        </text>
        <text x="14" y="83" fill="#929ca9" fontSize="11" fontFamily="JetBrains Mono, monospace">
          atomic byte-offset .ckpt
        </text>
      </g>

      {/* Arrows 1 -> 2 */}
      <line x1="217" y1="72" x2="262" y2="72" stroke="#FAFF69" strokeWidth="1.6" markerEnd="url(#arrow-y)" />
      <line x1="217" y1="216" x2="262" y2="216" stroke="#687280" strokeWidth="1.6" markerEnd="url(#arrow)" />

      {/* Stage 2: Lock-free Shard Workers */}
      <g transform="translate(268, 16)">
        <rect width="256" height="260" rx="8" fill="#111418" stroke="#FAFF69" strokeOpacity="0.45" />
        <text x="14" y="26" fill="#FAFF69" fontSize="11" fontFamily="JetBrains Mono, monospace" fontWeight="700">
          LOCK-FREE SHARDS (SO_REUSEPORT ×8)
        </text>
        <text x="14" y="46" fill="#929ca9" fontSize="11" fontFamily="JetBrains Mono, monospace">
          Zero mutex held during CPU work
        </text>

        <rect x="14" y="62" width="228" height="44" rx="5" fill="#161a20" stroke="#252b34" />
        <text x="24" y="81" fill="#eaedf1" fontSize="11.5" fontFamily="JetBrains Mono, monospace" fontWeight="600">
          1. Gzip Inflate + Protobuf / JSON
        </text>
        <text x="24" y="97" fill="#929ca9" fontSize="10.5" fontFamily="JetBrains Mono, monospace">
          zero-dep hand-written wire decoder
        </text>

        <rect x="14" y="116" width="228" height="44" rx="5" fill="#161a20" stroke="#252b34" />
        <text x="24" y="135" fill="#eaedf1" fontSize="11.5" fontFamily="JetBrains Mono, monospace" fontWeight="600">
          2. Filter + In-Place PII Redact
        </text>
        <text x="24" y="151" fill="#929ca9" fontSize="10.5" fontFamily="JetBrains Mono, monospace">
          status/latency/sev · email/bearer/key
        </text>

        <rect x="14" y="170" width="228" height="44" rx="5" fill="#161a20" stroke="#252b34" />
        <text x="24" y="189" fill="#eaedf1" fontSize="11.5" fontFamily="JetBrains Mono, monospace" fontWeight="600">
          3. RowBinary / JSONEachRow Encode
        </text>
        <text x="24" y="205" fill="#929ca9" fontSize="10.5" fontFamily="JetBrains Mono, monospace">
          ClickStack 16-col DateTime64(9) + Maps
        </text>

        <text x="14" y="242" fill="#687280" fontSize="10.5" fontFamily="JetBrains Mono, monospace">
          Backpressure: HTTP 429 / 413 on limit
        </text>
      </g>

      {/* Arrow 2 -> 3 */}
      <line x1="524" y1="146" x2="566" y2="146" stroke="#FAFF69" strokeWidth="1.6" markerEnd="url(#arrow-y)" />

      {/* Stage 3: Bounded Channel + 4-Way Flushers */}
      <g transform="translate(572, 24)">
        <rect width="265" height="244" rx="8" fill="#161a20" stroke="#323a46" />
        <text x="14" y="26" fill="#eaedf1" fontSize="11" fontFamily="JetBrains Mono, monospace" fontWeight="700">
          BOUNDED CHANNEL(8) + 4 FLUSHERS
        </text>
        <text x="14" y="45" fill="#929ca9" fontSize="11" fontFamily="JetBrains Mono, monospace">
          Zero-sleep dispatch at batch.max_rows
        </text>

        {[0, 1, 2, 3].map((idx) => (
          <g key={idx} transform={`translate(14, ${62 + idx * 34})`}>
            <rect width="237" height="26" rx="4" fill="#111418" stroke="#252b34" />
            <text x="10" y="17" fill="#FAFF69" fontSize="11" fontFamily="JetBrains Mono, monospace">
              flusher_{idx + 1}
            </text>
            <text x="92" y="17" fill="#929ca9" fontSize="10.5" fontFamily="JetBrains Mono, monospace">
              LZ4/Gzip + HTTP POST
            </text>
          </g>
        ))}

        <text x="14" y="218" fill="#929ca9" fontSize="10.5" fontFamily="JetBrains Mono, monospace">
          Retry backoff · .dlq spillover
        </text>
        <text x="14" y="233" fill="#929ca9" fontSize="10.5" fontFamily="JetBrains Mono, monospace">
          SIGTERM/SIGINT graceful drain
        </text>
      </g>

      {/* Arrow 3 -> 4 */}
      <line x1="837" y1="146" x2="880" y2="146" stroke="#FAFF69" strokeWidth="1.6" markerEnd="url(#arrow-y)" />

      {/* Stage 4: ClickHouse */}
      <g transform="translate(886, 48)">
        <rect width="222" height="196" rx="8" fill="#161a20" stroke="#FAFF69" strokeOpacity="0.6" />
        <text x="16" y="30" fill="#FAFF69" fontSize="12" fontFamily="JetBrains Mono, monospace" fontWeight="700">
          CLICKHOUSE 27.1+
        </text>
        <text x="16" y="52" fill="#eaedf1" fontSize="13" fontFamily="Inter, sans-serif" fontWeight="600">
          ClickStack / HyperDX
        </text>
        <text x="16" y="76" fill="#929ca9" fontSize="11" fontFamily="JetBrains Mono, monospace">
          table: otel_logs (16-col)
        </text>
        <text x="16" y="96" fill="#929ca9" fontSize="11" fontFamily="JetBrains Mono, monospace">
          engine: MergeTree
        </text>
        <text x="16" y="116" fill="#929ca9" fontSize="11" fontFamily="JetBrains Mono, monospace">
          codec: ZSTD(3) + bloom
        </text>
        <text x="16" y="136" fill="#929ca9" fontSize="11" fontFamily="JetBrains Mono, monospace">
          order: (5min, Service, Ts)
        </text>
        <rect x="16" y="152" width="190" height="26" rx="4" fill="rgba(250,255,105,0.12)" stroke="rgba(250,255,105,0.35)" />
        <text x="111" y="169" textAnchor="middle" fill="#FAFF69" fontSize="11" fontFamily="JetBrains Mono, monospace" fontWeight="600">
          1.43M rows/s verified
        </text>
      </g>
    </svg>
  </div>
);
