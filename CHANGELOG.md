# Changelog

All notable changes to chvein are documented here.

## [v0.1.0-alpha] - 2026-12-31

Initial public alpha release of **chvein**, a ClickHouse log gateway written in Blood (v0.0.28).

### Added
- `chvein serve`: SO_REUSEPORT sharded OTLP/HTTP receiver (protobuf + JSON, gzip-bounded decompression) with 4 pipelined ClickHouse flushers, live file tailing with inode/dev rotation detection, Prometheus `/metrics`, `/healthz`, `/readyz`, and graceful SIGTERM/SIGINT drain.
- `chvein ship`: streaming NDJSON file and stdin shipper with RowBinary+LZ4 and JSONEachRow+Gzip wire formats, multi-core `--workers`, atomic checkpointing, and directory-based DLQ.
- `chvein init`, `chvein otlp`, `chvein dlq-replay`, `chvein check-config`, and `chvein bench`.
- ClickStack / HyperDX 16-column `otel_logs` schema as default across all commands (plus `--schema compact`).
- Best-effort single-pass PII & secret redaction (emails, `Bearer` tokens, `sk-`/`ghp_` prefixes, and `api_key=`/`token=`/`password=`/`secret=` key-value pairs).
- Pre-built stripped Linux x86_64 binaries (`chvein-linux-x86_64`, `chvein-small-linux-x86_64`, `SHA256SUMS`) and distroless container image on GHCR.
