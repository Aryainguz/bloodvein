# Delivery and reliability

In short: chvein retries for as long as ClickHouse is down, refuses new logs rather than dropping accepted ones, and counts everything it could not deliver. Its queue is in memory, so a crash or `kill -9` loses what was in it. Some logs can arrive twice.

## What a response means

| Response to `POST /v1/logs` | Meaning |
|---|---|
| `200` | The logs are in chvein's memory. They are **not** in ClickHouse yet. |
| `400` | The request cannot be decoded. Sending it again will not help. |
| `401` | The [auth token](security.md) is missing or wrong. |
| `413` | The request is larger than `max_body_bytes` (16 MiB) after decompression. |
| `429` with `Retry-After` | The queue is full. OpenTelemetry SDKs wait and send again. |
| `503` with `Retry-After` | chvein is shutting down. SDKs send again. |

A batch goes to ClickHouse when it has 50,000 rows or 32 MiB, or after one second.

## When ClickHouse fails

`chvein serve` looks at the error:

| Problem | What happens |
|---|---|
| ClickHouse is down, slow or overloaded | Retried until it works, with growing pauses of up to 5 seconds |
| Setup mistake: missing table, wrong password | The same, and the reason is logged, so you can fix it without losing logs |
| ClickHouse refuses certain rows | The batch is split until only the bad rows are left. The rest is delivered. |

Meanwhile the queue fills up. At 1,000,000 rows or 64 MiB of encoded logs, new requests get `429` and file tailing pauses. Raise `max_queue_bytes` to ride out longer outages.

Rows that ClickHouse refuses go to the dead-letter directory. Without one they are gone: counted in `chvein_rows_lost_total` and logged as `rows_lost`.

If an insert times out (`timeout_ms`, 10 seconds) although ClickHouse accepted it, chvein cannot know that and sends it again. **Those logs are then stored twice.** To keep that rare, chvein allows each repeat more time, up to four times `timeout_ms`. Delivery is at least once, not exactly once.

A materialized view that fails on one row is a special case: ClickHouse may already have stored the other rows of that insert. chvein splits the batch to find the row, and rows next to it can be stored several times.

`chvein ship` and `chvein otlp` are meant for scripts, so they give up after `max_retries` (12, about 30 seconds), write the batch to the dead-letter directory if there is one, and exit with code 1.

## Dead-letter directory

Set `--dlq DIR`, `CHVEIN_DLQ_PATH` or `[retry] dlq_path`. chvein checks at startup that it can write there. It holds:

- `batch-*.dlq`: encoded batches, named with their format and compression.
- `malformed-*.rejected`: input lines that could not be parsed, as text.

Both were [masked](redaction.md) before they were written. If chvein creates the directory, only its own user can read it. An existing directory keeps its permissions. Send the batches again with:

```bash
chvein dlq-replay /var/lib/chvein/dlq
```

A file is deleted once ClickHouse has accepted it. If some of its rows are refused again, only those stay. `dlq-replay` ignores `.rejected` files; fix the lines and use `chvein ship`.

## Checkpoints

With `--checkpoint FILE`, `serve --tail` and `ship FILE` remember how far each file was delivered, and continue there after a restart.

- The position only moves past lines that ClickHouse accepted or that are safely in the dead-letter directory.
- If rows are lost, the checkpoint stops moving and `chvein_checkpoint_halted` becomes 1. A restart then reads those lines again.
- `ship` reads a half-written last line again on its next run. Until the line is complete, it counts as malformed.
- After a crash, the last batches are read and sent again, so some lines may be stored twice.

## Shutdown

On `SIGTERM` or Ctrl+C, `serve` stops accepting requests and sends what is queued. That takes at most `drain_timeout_ms` (10 seconds). What is left then goes to the dead-letter directory. Without one, or if it cannot be written, chvein logs exactly how many rows were lost (`rows_lost_at_shutdown`) and exits with code 1.

Give your service manager more time than `drain_timeout_ms` before it kills the process. The bundled systemd and Kubernetes files do.

## What can still be lost

- Logs that got a `200` but were still in memory, if chvein is killed, runs out of memory or the machine fails. chvein has no write-ahead log. For logs from files, a checkpoint closes this gap.
- Lines written to a rotated file more than about three seconds after the new file has started.
- Refused or undelivered rows, if there is no dead-letter directory or its disk is full.
- Logs an SDK drops itself, because its own buffer fills up while chvein answers `429`.
- Lines over 1 MiB. They are counted as malformed, not cut.
