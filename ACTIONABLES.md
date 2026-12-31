# Actionables & Deployment Checklist

Everything required to deploy `vein` into your own environment.

## 1. Environment Variables

| Variable | Required | Example | Notes |
|---|---|---|---|
| `VEIN_CLICKHOUSE_ENDPOINT` | Yes | `http://127.0.0.1:8123` | Plain `http://` only (use local TLS proxy/Envoy/WireGuard if crossing untrusted networks) |
| `VEIN_CLICKHOUSE_DATABASE` | No (default `default`) | `observability` | Alphanumeric + `_` only |
| `VEIN_CLICKHOUSE_TABLE` | No (default `otel_logs`) | `otel_logs` | Must match `schema/clickhouse.sql` |
| `VEIN_CLICKHOUSE_USER` | If CH auth enabled | `vein_writer` | Grant `INSERT` on target table |
| `VEIN_CLICKHOUSE_PASSWORD` | If CH auth enabled | `<secret>` | Keep in `/etc/vein/secrets.env` (`chmod 600`) |

## 2. ClickHouse Setup

1. Apply `schema/clickhouse.sql` to create `otel_logs` (or your chosen table).
2. Create a least-privilege writer user:
   ```sql
   CREATE USER IF NOT EXISTS vein_writer IDENTIFIED BY '<strong-password>';
   GRANT INSERT ON default.otel_logs TO vein_writer;
   ```
3. For optimal throughput, use `--format rowbinary --compression lz4 --batch-rows 50000 --batch-bytes 33554432`.

## 3. Operational Hygiene

- **Checkpoints:** Point `--checkpoint` to a persistent local disk path (`/var/lib/vein/*.ckpt`) owned by the `vein` user.
- **DLQ Replay:** Monitor `/var/spool/vein/dlq` for `.dlq` files; run `vein dlq-replay /var/spool/vein/dlq` via cron/timer or after ClickHouse maintenance.
- **TLS:** If ClickHouse is remote (e.g. ClickHouse Cloud on port 8443), run a local `stunnel` / `envoy` / `caddy` reverse proxy listening on `127.0.0.1:18123` forwarding to `https://<host>:8443`.

## 4. Publishing to GitHub (Local Repo)

All commits are currently local on `main` (not pushed). To push:
```bash
git remote -v
git push -u origin main
```
