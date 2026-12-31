# Operations

## systemd

[`deploy/chvein.service`](../deploy/chvein.service) runs chvein as an unprivileged, sandboxed user that exists only while the service runs. State lives in `/var/lib/chvein`.

```bash
sudo install -m 0755 chvein-linux-$(uname -m) /usr/local/bin/chvein
sudo install -Dm 0644 deploy/chvein.toml.example /etc/chvein/chvein.toml
sudo install -Dm 0644 deploy/chvein.service /etc/systemd/system/chvein.service
echo 'CHVEIN_CLICKHOUSE_PASSWORD=...' | sudo install -m 0600 /dev/stdin /etc/chvein/secrets.env
sudo systemctl daemon-reload && sudo systemctl enable --now chvein
journalctl -u chvein -f
```

The service can read logs that belong to the group `adm`, as most of `/var/log` does on Debian and Ubuntu. For other files, add their group to `SupplementaryGroups=`.

## Kubernetes

[`deploy/k8s-daemonset.yaml`](../deploy/k8s-daemonset.yaml) runs one chvein per node. It accepts OTLP from the pods on that node and follows their container logs in `/var/log/pods`.

```bash
kubectl create namespace observability
kubectl -n observability create secret generic chvein-clickhouse \
  --from-literal=user=chvein_writer --from-literal=password='...'
kubectl apply -f deploy/k8s-daemonset.yaml
```

Set `endpoint` in the ConfigMap to your ClickHouse first. Applications send to `http://chvein.observability:4318`; the Service keeps that traffic on the node.

- Container log files belong to root, so the pod runs as user 0, but without any capability, with a read-only root filesystem, no privilege escalation and the default seccomp profile. If you only need OTLP, delete the `logs` volume and set `runAsUser: 65532`.
- Checkpoints and undelivered batches are kept in `/var/lib/chvein` on the node, so they survive a pod restart.
- Pod name and namespace are part of the log file's path, which chvein does not add to the records. If you need Kubernetes metadata, send OTLP from the applications or use the OpenTelemetry Collector.

## Docker

```bash
docker run -d --name chvein -p 127.0.0.1:4318:4318 -v chvein-state:/state \
  -e CHVEIN_CLICKHOUSE_ENDPOINT=http://clickhouse.internal:8123 ghcr.io/aryainguz/chvein:v0.2.0-alpha
```

The image runs as user 65532 and keeps checkpoints and undelivered batches in `/state`. Its configuration is [`deploy/docker/chvein.toml`](../deploy/docker/chvein.toml); change it with environment variables, or mount your own at `/etc/chvein/chvein.toml`.

## Health

| Endpoint | Answer |
|---|---|
| `GET /healthz` | `200` while the process runs. Use it as the liveness probe. |
| `GET /readyz` | `200` while sending logs makes sense, also during a short ClickHouse outage, then with `"status":"degraded"`. `503` only during shutdown, and when the queue is full and nothing was delivered for 10 seconds. |

## Metrics

`GET /metrics` answers in the Prometheus format.

| Metric | Meaning |
|---|---|
| `chvein_rows_in_total` | Records received, from OTLP and files |
| `chvein_rows_out_total` | Records queued for ClickHouse |
| `chvein_rows_dropped_total` | Records removed by filters |
| `chvein_rows_redacted_total` | Records that went through masking, whether or not anything was masked |
| `chvein_rows_malformed_total` | Lines that could not be parsed |
| `chvein_rows_delivered_total` | Records ClickHouse accepted |
| `chvein_rows_failed_total` | Records that did not reach ClickHouse: saved in the dead-letter directory, or lost |
| `chvein_rows_lost_total` | Accepted records that are gone |
| `chvein_batches_flushed_total`, `chvein_batches_failed_total` | Batches delivered and not delivered |
| `chvein_retries_total` | Failed attempts that were repeated |
| `chvein_dlq_batches_total` | Batches written to the dead-letter directory |
| `chvein_queue_depth`, `chvein_queue_bytes` | Rows and bytes waiting in memory |
| `chvein_checkpoint_halted` | 1 if the checkpoint stopped because rows were lost |
| `chvein_last_success_timestamp_seconds` | Time of the last successful insert |
| `chvein_http_requests_total` | Requests, by `endpoint` and `status` |
| `chvein_flush_latency_seconds` | Histogram of insert times |

Three alerts cover most problems:

```yaml
- alert: ChveinLosesLogs
  expr: increase(chvein_rows_lost_total[5m]) > 0
- alert: ChveinCannotDeliver
  expr: chvein_queue_depth > 0 and time() - chvein_last_success_timestamp_seconds > 60
  for: 1m
- alert: ChveinRefusesLogs
  expr: rate(chvein_http_requests_total{endpoint="/v1/logs",status="429"}[5m]) > 0
```

## Memory

Memory is bounded by the queue: up to `max_queue_bytes` (64 MiB) of encoded rows waiting, plus the batches being compressed and sent and the requests being decoded. The Kubernetes and systemd files allow 512 MiB. Raise that limit together with `max_queue_bytes`.

## Troubleshooting

chvein writes one JSON object per event to stderr.

| Symptom | Likely cause |
|---|---|
| `insert_failed_retrying` in the log | The message has ClickHouse's own error. Table missing: run `chvein init` or set `create_table`. Authentication failed: check user and password. |
| `connection refused` from another machine or container | chvein listens on `127.0.0.1` by default. Use `--listen 0.0.0.0:4318` and a [token](security.md). |
| An SDK reports errors about port 4317, or HTTP/2 | It uses gRPC. Set `OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf` and port 4318. |
| `404` for `/v1/traces` or `/v1/metrics` | chvein only takes logs. Set `OTEL_TRACES_EXPORTER=none` and `OTEL_METRICS_EXPORTER=none`. |
| `ship` says all lines are malformed | The file is not JSON lines. Add `--raw-text`. |
| Nothing arrives, no errors | Look at `chvein_rows_dropped_total`: a filter may remove everything. Then compare database and table in `chvein check-config`. |
| Something useful became `[REDACTED]` | Add its name to [`allow_keys`](redaction.md#settings). |
| `check-config` looks different from what you wrote | A `CHVEIN_*` variable or a flag overrides the file. |

`https://` endpoints are refused: see [No TLS](security.md#no-tls).
