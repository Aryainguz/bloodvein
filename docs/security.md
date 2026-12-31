# Security

## Who can send logs

`chvein serve` listens on `127.0.0.1:4318`, so by default only the same machine can reach it. To accept logs from elsewhere:

```bash
export CHVEIN_AUTH_TOKEN="$(openssl rand -hex 32)"
chvein serve --listen 0.0.0.0:4318
```

With a token set, `POST /v1/logs` needs the header `Authorization: Bearer <token>` and answers `401` without it. In an OpenTelemetry SDK:

```bash
export OTEL_EXPORTER_OTLP_HEADERS="Authorization=Bearer%20<token>"
```

- There is no command-line flag for the token, because other users can read command lines. It can also be set as `[server] auth_token`.
- `/healthz`, `/readyz` and `/metrics` stay open. They contain counts, not log content.
- Without a token, anyone who can reach the port can write logs. chvein warns at startup if it listens on more than the loopback address without one.
- The container image listens on `0.0.0.0` inside its own network. What can reach it is up to `docker run -p` or your orchestrator.

## No TLS

chvein speaks plain HTTP on both sides. The TLS library of the Blood compiler has not been audited, so `https://` endpoints are refused at startup instead of being used in the clear. Put a proxy next to chvein.

**To ClickHouse Cloud or a remote ClickHouse**, [`deploy/clickhouse-cloud/`](../deploy/clickhouse-cloud/) runs chvein with an nginx beside it that opens the TLS connection and verifies the server's certificate:

```bash
cd deploy/clickhouse-cloud
cp .env.example .env    # host name, user and password
docker compose up
```

The proxy was tested against a public ClickHouse over HTTPS, and refuses untrusted and mismatched certificates. It has not been tested with a ClickHouse Cloud account.

**From senders outside your network**, put the TLS-terminating proxy you already use (nginx, Caddy, Envoy, an ingress) in front of port 4318, and set a token.

## ClickHouse user

Do not run it as `default` in production. Create the table once with an administrator, then give chvein a user that can only insert:

```sql
CREATE USER chvein_writer IDENTIFIED BY '...';
GRANT INSERT ON default.otel_logs TO chvein_writer;
```

Pass the password as `CHVEIN_CLICKHOUSE_PASSWORD` or in the TOML file. `--password` works, but is visible in the process list. `chvein check-config` prints secrets as `********`.

## Files

The dead-letter directory contains logs. chvein [masks](redaction.md) them first, but masking is best effort: keep the directory private.

## Verify a download

Every release has a `SHA256SUMS` file and a signed build provenance attestation:

```bash
gh attestation verify chvein-linux-x86_64 --repo Aryainguz/chvein
```

## Report a problem

Open a [GitHub issue](https://github.com/Aryainguz/chvein/issues) that only says you found a security problem, without details, to get a private contact.
