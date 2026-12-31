import React from 'react';

export const ArchitectureDiagram: React.FC = () => (
  <div style={{ overflowX: 'auto', padding: '12px 0' }}>
    <svg
      viewBox="0 0 1120 276"
      width="100%"
      role="img"
      aria-label="chvein sharded multi-core ingest and 4-way pipelined ClickHouse architecture"
      style={{ display: 'block', minWidth: 680 }}
    >
      <defs>
        <marker id="ch-arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#7a7a7a" />
        </marker>
        <marker id="ch-arr-y" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#FAFF69" />
        </marker>
      </defs>

      {/* Sources */}
      <g transform="translate(8, 20)">
        <rect width="210" height="96" rx="6" fill="#181818" stroke="rgba(255,255,255,0.14)" />
        <text x="16" y="28" fill="#FAFF69" fontSize="11.5" fontFamily="JetBrains Mono, monospace" fontWeight="600">
          :4318/v1/logs
        </text>
        <text x="16" y="50" fill="#ffffff" fontSize="14" fontFamily="Inter, sans-serif" fontWeight="600">
          OTLP/HTTP Protobuf &amp; JSON
        </text>
        <text x="16" y="72" fill="#9a9a9a" fontSize="12" fontFamily="Inter, sans-serif">
          Bounded gzip (16 MiB cap)
        </text>
      </g>

      <g transform="translate(8, 156)">
        <rect width="210" height="96" rx="6" fill="#181818" stroke="rgba(255,255,255,0.14)" />
        <text x="16" y="28" fill="#b3b3b3" fontSize="11.5" fontFamily="JetBrains Mono, monospace" fontWeight="600">
          chvein ship / --tail
        </text>
        <text x="16" y="50" fill="#ffffff" fontSize="14" fontFamily="Inter, sans-serif" fontWeight="600">
          NDJSON Files &amp; stdin
        </text>
        <text x="16" y="72" fill="#9a9a9a" fontSize="12" fontFamily="Inter, sans-serif">
          Byte-range split + atomic .ckpt
        </text>
      </g>

      <line x1="218" y1="68" x2="266" y2="68" stroke="#FAFF69" strokeWidth="1.5" markerEnd="url(#ch-arr-y)" />
      <line x1="218" y1="204" x2="266" y2="204" stroke="#7a7a7a" strokeWidth="1.5" markerEnd="url(#ch-arr)" />

      {/* Lock-free Shards */}
      <g transform="translate(274, 14)">
        <rect width="268" height="246" rx="6" fill="#181818" stroke="rgba(250,255,105,0.45)" />
        <text x="18" y="30" fill="#FAFF69" fontSize="12" fontFamily="JetBrains Mono, monospace" fontWeight="600">
          SO_REUSEPORT SHARDS (×8)
        </text>
        <text x="18" y="50" fill="#9a9a9a" fontSize="12" fontFamily="Inter, sans-serif">
          All CPU work runs off the mutex
        </text>

        <line x1="18" y1="68" x2="250" y2="68" stroke="rgba(255,255,255,0.08)" />
        <text x="18" y="92" fill="#ffffff" fontSize="13" fontFamily="Inter, sans-serif" fontWeight="500">
          1. Gzip inflate + zero-dep decode
        </text>
        <text x="18" y="110" fill="#7a7a7a" fontSize="12" fontFamily="Inter, sans-serif">
          Protobuf wire parser or NDJSON
        </text>

        <text x="18" y="142" fill="#ffffff" fontSize="13" fontFamily="Inter, sans-serif" fontWeight="500">
          2. Filter &amp; in-place PII redaction
        </text>
        <text x="18" y="160" fill="#7a7a7a" fontSize="12" fontFamily="Inter, sans-serif">
          Drop noise · scrub emails, tokens, keys
        </text>

        <text x="18" y="192" fill="#ffffff" fontSize="13" fontFamily="Inter, sans-serif" fontWeight="500">
          3. RowBinary / JSONEachRow encode
        </text>
        <text x="18" y="210" fill="#7a7a7a" fontSize="12" fontFamily="Inter, sans-serif">
          ClickStack 16-col DateTime64(9) + Maps
        </text>
      </g>

      <line x1="542" y1="137" x2="588" y2="137" stroke="#FAFF69" strokeWidth="1.5" markerEnd="url(#ch-arr-y)" />

      {/* 4-Way Flushers */}
      <g transform="translate(596, 20)">
        <rect width="256" height="234" rx="6" fill="#181818" stroke="rgba(255,255,255,0.14)" />
        <text x="18" y="30" fill="#ffffff" fontSize="12" fontFamily="JetBrains Mono, monospace" fontWeight="600">
          CHANNEL(8) + 4 FLUSHERS
        </text>
        <text x="18" y="50" fill="#9a9a9a" fontSize="12" fontFamily="Inter, sans-serif">
          Immediate dispatch at batch.max_rows
        </text>

        {[0, 1, 2, 3].map((i) => (
          <g key={i} transform={`translate(18, ${68 + i * 32})`}>
            <rect width="220" height="24" rx="4" fill="#111111" stroke="rgba(255,255,255,0.09)" />
            <text x="10" y="16" fill="#FAFF69" fontSize="11" fontFamily="JetBrains Mono, monospace">
              worker_{i + 1}
            </text>
            <text x="82" y="16" fill="#b3b3b3" fontSize="11" fontFamily="JetBrains Mono, monospace">
              LZ4/Gzip + HTTP POST
            </text>
          </g>
        ))}

        <text x="18" y="216" fill="#7a7a7a" fontSize="11.5" fontFamily="Inter, sans-serif">
          Retry backoff · .dlq spillover · SIGTERM drain
        </text>
      </g>

      <line x1="852" y1="137" x2="896" y2="137" stroke="#FAFF69" strokeWidth="1.5" markerEnd="url(#ch-arr-y)" />

      {/* ClickHouse */}
      <g transform="translate(904, 42)">
        <rect width="208" height="190" rx="6" fill="#181818" stroke="#FAFF69" strokeOpacity="0.65" />
        <text x="18" y="32" fill="#FAFF69" fontSize="12" fontFamily="JetBrains Mono, monospace" fontWeight="700">
          CLICKHOUSE 27.1+
        </text>
        <text x="18" y="56" fill="#ffffff" fontSize="15" fontFamily="Inter, sans-serif" fontWeight="600">
          ClickStack otel_logs
        </text>
        <text x="18" y="84" fill="#9a9a9a" fontSize="12.5" fontFamily="Inter, sans-serif">
          16-col MergeTree schema
        </text>
        <text x="18" y="106" fill="#9a9a9a" fontSize="12.5" fontFamily="Inter, sans-serif">
          ZSTD(3) + bloom indexes
        </text>
        <text x="18" y="128" fill="#9a9a9a" fontSize="12.5" fontFamily="Inter, sans-serif">
          HyperDX ready out of box
        </text>
        <text x="18" y="166" fill="#FAFF69" fontSize="13" fontFamily="JetBrains Mono, monospace" fontWeight="600">
          1.43M rows/s verified
        </text>
      </g>
    </svg>
  </div>
);
