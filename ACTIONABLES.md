# Actionables & Deployment Checklist

Everything required to deploy `chvein` into your own environment.

## 1. Build Release Binaries

```bash
./scripts/build-release.sh
# Produces bin/chvein-native (2.5 MiB), bin/chvein-generic (2.8 MiB), bin/chvein-small (1.9 MiB), and bin/SHA256SUMS
```

## 2. Environment Variables (Override `chvein.toml`)

| Variable | Required | Example | Notes |
|---|---|---|---|
| `CHVEIN_CONFIG` | Optional | `/etc/vein/chvein.toml` | Path to TOML config file |
| `CHVEIN_LISTEN_HOST` / `CHVEIN_LISTEN_PORT` | Optional | `0.0.0.0` / `4318` | HTTP OTLP + metrics bind address |
| `CHVEIN_CLICKHOUSE_ENDPOINT` | Yes | `http://127.0.0.1:8123` | Plain `http://` only (use local TLS proxy/Envoy/WireGuard over untrusted networks) |
| `CHVEIN_CLICKHOUSE_DATABASE` | No (default `default`) | `default` | Alphanumeric + `_` only |
| `CHVEIN_CLICKHOUSE_TABLE` | No (default `otel_logs`) | `otel_logs` | Official ClickStack/HyperDX schema via `chvein init` |
| `CHVEIN_CLICKHOUSE_USER` | If CH auth enabled | `vein_writer` | Grant `INSERT` on target table |
| `CHVEIN_CLICKHOUSE_PASSWORD` | If CH auth enabled | `<secret>` | Keep in `/etc/vein/secrets.env` (`chmod 600`) or K8s Secret |
| `CHVEIN_SCHEMA` | No | `clickstack` | `clickstack` (16-col HyperDX) or `compact` (11-col) |
| `CHVEIN_DLQ_PATH` | Recommended | `/var/spool/chvein/dlq` | Spills failed batches after retry exhaustion |
| `CHVEIN_CHECKPOINT_PATH` | Recommended | `/var/lib/chvein/vein.ckpt` | Atomic byte-offset state for file tailing |

## 3. ClickHouse / ClickStack Setup

1. Run `chvein init --endpoint http://127.0.0.1:8123` (or start `chvein serve --create-table`) to create `otel_logs`.
2. Create a least-privilege writer user:
   ```sql
   CREATE USER IF NOT EXISTS vein_writer IDENTIFIED BY '<strong-password>';
   GRANT INSERT ON default.otel_logs TO vein_writer;
   ```
3. Point OTel SDKs at `chvein`:
   ```bash
   export OTEL_EXPORTER_OTLP_ENDPOINT="http://<vein-host>:4318"
   export OTEL_EXPORTER_OTLP_PROTOCOL="http/protobuf"
   ```
4. Scrape `http://<vein-host>:4318/metrics` from Prometheus; configure liveness on `/healthz` and readiness on `/readyz`.

## 4. Pushing Local Commits to GitHub

All Phase 3 commits are local on `main` (not pushed). To push to `https://github.com/Aryainguz/chvein.git`:
```bash
git push origin main
```
