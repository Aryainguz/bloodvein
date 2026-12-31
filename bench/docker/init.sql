CREATE DATABASE IF NOT EXISTS default;

CREATE TABLE IF NOT EXISTS default.otel_logs (
    Timestamp      Int64,
    SeverityText   LowCardinality(String),
    SeverityNumber UInt8,
    ServiceName    LowCardinality(String),
    TraceId        String,
    SpanId         String,
    StatusCode     Int64,
    LatencyMs      Int64,
    Path           String,
    Body           String,
    LogAttributes  String
) ENGINE = MergeTree()
ORDER BY (ServiceName, SeverityNumber, Timestamp);
