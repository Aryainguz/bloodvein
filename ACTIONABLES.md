# ACTIONABLES.md — Deployment & Configuration Checklist

Everything you need to configure before running `vein` against your ClickHouse / ClickStack instance.

## 1. ClickHouse Table Setup

Run `bench/docker/init.sql` on your ClickHouse instance before using `--format rowbinary` (column order must match exactly):

```sql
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
```

## 2. Required & Optional Environment Variables

| Variable | Default | Required? | Purpose |
|---|---|---|---|
| `VEIN_CLICKHOUSE_ENDPOINT` | `http://127.0.0.1:8123` | Yes (prod) | ClickHouse HTTP endpoint (or local TLS proxy URL) |
| `VEIN_CLICKHOUSE_DATABASE` | `default` | Optional | Target ClickHouse database |
| `VEIN_CLICKHOUSE_TABLE` | `otel_logs` | Optional | Target ClickHouse table |
| `VEIN_CLICKHOUSE_USER` | `default` | Yes (prod) | ClickHouse `X-ClickHouse-User` header |
| `VEIN_CLICKHOUSE_PASSWORD` | `""` (empty) | Yes (prod) | ClickHouse `X-ClickHouse-Key` header (never commit!) |
| `VEIN_FORMAT` | `json` | Optional | `json` (`JSONEachRow`) or `rowbinary` (`RowBinary`, fastest) |
| `VEIN_COMPRESSION` | `gzip` | Optional | `none`, `gzip`, or `lz4` (recommended with `rowbinary`) |
| `VEIN_CHECKPOINT_PATH` | `""` (disabled) | Recommended | Path to durable file-offset checkpoint JSON |
| `VEIN_DLQ_PATH` | `""` (disabled) | Recommended | Path prefix for dead-letter batch files on exhausted retries |

Verify your resolved configuration without sending traffic:
```sh
./bin/vein-native check-config
```

## 3. Production Networking (TLS)

`vein` v1 intentionally compiles with `tls.Disabled` because Blood's `pkg/tls` is unaudited.
- **Same-host / VPC:** Point `VEIN_CLICKHOUSE_ENDPOINT` at `http://<private-ip>:8123`.
- **ClickHouse Cloud / Public HTTPS:** Run a local TLS-terminating proxy (e.g. Caddy, Nginx, or Envoy listening on `http://127.0.0.1:8123` forwarding to `https://<your-service>.clickhouse.cloud:8443`).

## 4. Push to Private GitHub Repo

This repository was built and committed locally at `/workspace/vein` (`gh` was not authenticated on this machine). Once authenticated locally, create and push the private repo:

```sh
cd /workspace/vein
gh auth login
gh repo create Aryainguz/vein --private --source=. --push
```

## 5. Run Live Docker ClickHouse Benchmark (Optional)

On your Mac or any Docker host, run:
```sh
./bench/docker/run-docker-bench.sh
```
