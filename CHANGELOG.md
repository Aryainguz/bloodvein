# Changelog

All notable changes to chvein are documented here.

## [v0.2.0-alpha] - 2027-01-01

### Breaking
- `serve` listens on `127.0.0.1` by default. Use `--listen 0.0.0.0:4318` to accept logs from other machines.
- Unknown TOML keys, ambiguous listen addresses, and flags that do not apply to a command exit with code 2.
- Dead-letter batches are named `batch-<time>-<sequence>.<format>.<compression>.dlq`. `dlq-replay` still reads files with the old names.
- `serve` retries outages without a limit. `max_retries` (now 12) only applies to `ship` and `otlp`.

### Added
- Input: any JSON object with common field names, Docker `json-file` and Kubernetes CRI lines, plain text with `--raw-text`. Unknown fields become attributes.
- File following: `*` and `?` patterns, symlinks, rename and copytruncate rotation, including rotations while chvein was stopped.
- Masking by attribute name, key format, header and URL, also inside nested OTLP and NDJSON values; `[redact] extra_keys` and `allow_keys`.
- `[server] auth_token`, `max_queue_bytes`, `max_connections` and `drain_timeout_ms`.
- Metrics for delivered, failed and lost rows, queue bytes, halted checkpoints and the last success.
- `COMMAND --help` with defaults and environment variables; `check-config` prints the resolved configuration.
- Linux arm64 binaries, a multi-architecture image, and build attestations.
- A demo with ClickHouse, HyperDX and a sample app, a TLS proxy recipe for ClickHouse Cloud, and documentation on the website.
- `bench/run.py`, which runs every benchmark, checks row counts and records where the numbers come from; `docker compose` and GitHub workflow versions of it.

### Fixed
- Rows that ClickHouse refuses are isolated instead of failing their whole batch.
- The compact table layout always stores timestamps in nanoseconds. Whole numbers used to keep their unit.
- OTLP protobuf and JSON requests with the same content produce the same rows, including array and map values.
- `input_tokens=512` and similar telemetry is no longer masked.
- The systemd unit could not write its dead-letter directory, and the Kubernetes manifest could not follow container logs.

### Changed
- The portable x86_64 binary grew from 2.8 to 3.4 MiB with the added features.
- The published benchmark numbers were measured again with this version on a public GitHub runner. Go and Rust are described as what they are: two small shippers written for the comparison.

## [v0.1.1-alpha] - 2026-12-31

### Changed
- NDJSON input now requires only `msg`. Other missing fields get defaults; a missing timestamp uses the ingestion time.
- Malformed NDJSON lines are saved to the configured DLQ directory as `malformed-*.rejected` files for correction and reshipping.
- `chvein ship` exits with code 1 when more than 10% of input lines are malformed, or when every line is malformed. Use `--max-malformed-percent` to change the limit.

### Fixed
- Clearer errors for unknown command-line flags and invalid TOML.
- Documented binary sizes now distinguish local native builds from the portable Linux downloads.
- Fixed incorrect binary paths in some benchmark scripts and removed remaining references to the project's old name.

## [v0.1.0-alpha] - 2026-12-31

Initial public alpha release of **chvein**, a ClickHouse log gateway written in Blood (v0.0.28).

### Added
- `chvein serve`: SO_REUSEPORT sharded OTLP/HTTP receiver (protobuf + JSON, gzip-bounded decompression) with 4 pipelined ClickHouse flushers, live file tailing with inode/dev rotation detection, Prometheus `/metrics`, `/healthz`, `/readyz`, and graceful SIGTERM/SIGINT drain.
- `chvein ship`: streaming NDJSON file and stdin shipper with RowBinary+LZ4 and JSONEachRow+Gzip wire formats, multi-core `--workers`, atomic checkpointing, and directory-based DLQ.
- `chvein init`, `chvein otlp`, `chvein dlq-replay`, `chvein check-config`, and `chvein bench`.
- ClickStack / HyperDX 16-column `otel_logs` schema as default across all commands (plus `--schema compact`).
- Best-effort single-pass PII & secret redaction (emails, `Bearer` tokens, `sk-`/`ghp_` prefixes, and `api_key=`/`token=`/`password=`/`secret=` key-value pairs).
- Pre-built stripped Linux x86_64 binaries (`chvein-linux-x86_64`, `chvein-small-linux-x86_64`, `SHA256SUMS`) and distroless container image on GHCR.
