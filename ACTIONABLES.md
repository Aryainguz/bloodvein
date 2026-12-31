# Actionables & Deployment Checklist

Everything required to deploy `vein` into your own environment.

## 1. Build Release Binaries

```bash
./scripts/build-release.sh
# Produces bin/vein-native (2.5 MiB), bin/vein-generic (2.8 MiB), bin/vein-small (1.9 MiB), and bin/SHA256SUMS
```

## 2. Environment Variables (Override `vein.toml`)

| Variable | Required | Example | Notes |
|---|---|---|---|
| `VEIN_CONFIG` | Optional | `/etc/vein/vein.toml` | Path to TOML config file |
| `VEIN_LISTEN_HOST` / `VEIN_LISTEN_PORT` | Optional | `0.0.0.0` / `4318` | HTTP OTLP + metrics bind address |
| `VEIN_CLICKHOUSE_ENDPOINT` | Yes | `http://127.0.0.1:8123` | Plain `http://` only (use local TLS proxy/Envoy/WireGuard over untrusted networks) |
| `VEIN_CLICKHOUSE_DATABASE` | No (default `default`) | `default` | Alphanumeric + `_` only |
| `VEIN_CLICKHOUSE_TABLE` | No (default `otel_logs`) | `otel_logs` | Official ClickStack/HyperDX schema via `vein init` |
| `VEIN_CLICKHOUSE_USER` | If CH auth enabled | `vein_writer` | Grant `INSERT` on target table |
| `VEIN_CLICKHOUSE_PASSWORD` | If CH auth enabled | `<secret>` | Keep in `/etc/vein/secrets.env` (`chmod 600`) or K8s Secret |
| `VEIN_SCHEMA` | No | `clickstack` | `clickstack` (16-col HyperDX) or `compact` (11-col) |
| `VEIN_DLQ_PATH` | Recommended | `/var/spool/vein/dlq` | Spills failed batches after retry exhaustion |
| `VEIN_CHECKPOINT_PATH` | Recommended | `/var/lib/vein/vein.ckpt` | Atomic byte-offset state for file tailing |

## 3. ClickHouse / ClickStack Setup

1. Run `vein init --endpoint http://127.0.0.1:8123` (or start `vein serve --create-table`) to create `otel_logs`.
2. Create a least-privilege writer user:
   ```sql
   CREATE USER IF NOT EXISTS vein_writer IDENTIFIED BY '<strong-password>';
   GRANT INSERT ON default.otel_logs TO vein_writer;
   ```
3. Point OTel SDKs at `vein`:
   ```bash
   export OTEL_EXPORTER_OTLP_ENDPOINT="http://<vein-host>:4318"
   export OTEL_EXPORTER_OTLP_PROTOCOL="http/protobuf"
   ```
4. Scrape `http://<vein-host>:4318/metrics` from Prometheus; configure liveness on `/healthz` and readiness on `/readyz`.

## 4. Pushing Local Commits to GitHub

All Phase 3 commits are local on `main` (not pushed). To push to `https://github.com/Aryainguz/bloodvein.git`:
```bash
git push origin main
```
