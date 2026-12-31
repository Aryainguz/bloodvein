# Configuration

Every setting has a default, so `chvein serve` runs without a file. Settings can come from four places. Later ones win:

1. defaults
2. a TOML file, given with `--config FILE` or `CHVEIN_CONFIG`
3. `CHVEIN_*` environment variables
4. command-line flags

See what chvein would use, with secrets hidden:

```bash
chvein check-config --config chvein.toml
```

Mistakes stop chvein with exit code 2 and a message that names the setting: unknown keys, unknown flags, values out of range, flags that the command does not use. The output of `check-config` is itself a valid configuration file, apart from the hidden secrets.

A commented example is in [`deploy/chvein.toml.example`](../deploy/chvein.toml.example).

## Reference

Defaults are those of `serve`. Where `ship` and `otlp` differ, see [below](#defaults-of-ship-and-otlp). An empty cell means the setting has no flag or no variable.

### `[server]`

Only `chvein serve` uses this section.

| Key | Default | Flag | Environment | Meaning |
|---|---|---|---|---|
| `host` | `"127.0.0.1"` | `--listen HOST:PORT` | `CHVEIN_LISTEN_HOST` | IPv4 address or `localhost`; `0.0.0.0` means all interfaces |
| `port` | `4318` | `--listen HOST:PORT` | `CHVEIN_LISTEN_PORT` | |
| `auth_token` | `""` | | `CHVEIN_AUTH_TOKEN` | Senders must present this bearer token. Empty turns the check off. |
| `create_table` | `false` | `--create-table` | | Create the table at startup if it does not exist |
| `workers` | `0` | `--workers N` | `CHVEIN_WORKERS` | Receiving threads; 0 means one per core, at most 8 |
| `max_body_bytes` | `16777216` | | | Largest request, after decompression |
| `max_queue_rows` | `1000000` | | | Rows held in memory before senders get `429` |
| `max_queue_bytes` | `67108864` | | | The same limit in bytes of encoded rows |
| `max_connections` | `4096` | | | Open connections |
| `drain_timeout_ms` | `10000` | | | How long a shutdown keeps trying to deliver |

### `[clickhouse]`

| Key | Default | Flag | Environment | Meaning |
|---|---|---|---|---|
| `endpoint` | `"http://127.0.0.1:8123"` | `--endpoint URL` | `CHVEIN_CLICKHOUSE_ENDPOINT` | HTTP interface. Only `http://`, see [Security](security.md#no-tls). |
| `database` | `"default"` | `--database DB` | `CHVEIN_CLICKHOUSE_DATABASE` | |
| `table` | `"otel_logs"` | `--table TABLE` | `CHVEIN_CLICKHOUSE_TABLE` | |
| `user` | `"default"` | `--user USER` | `CHVEIN_CLICKHOUSE_USER` | |
| `password` | `""` | `--password PASS` | `CHVEIN_CLICKHOUSE_PASSWORD` | Prefer the variable or the file: flags are visible in the process list |
| `timeout_ms` | `10000` | | | Limit for one insert |

### `[batch]`

| Key | Default | Flag | Environment | Meaning |
|---|---|---|---|---|
| `max_rows` | `50000` | `--batch-rows N` | | Send a batch at this many rows |
| `max_bytes` | `33554432` | `--batch-bytes N` | | or at this many bytes before compression |
| `flush_interval_ms` | `1000` | `--flush-ms N` | | or after this time; 0 waits for a full batch |
| `format` | `"rowbinary"` | `--format NAME` | `CHVEIN_FORMAT` | `rowbinary` or `json` (JSONEachRow) |
| `compression` | `"lz4"` | `--compression NAME` | `CHVEIN_COMPRESSION` | `lz4`, `gzip` or `none` |
| `gzip_level` | `6` | `--gzip-level N` | | 1 to 9 |
| `schema` | `"clickstack"` | `--schema NAME` | `CHVEIN_SCHEMA` | [Table layout](formats.md#table-layouts): `clickstack` or `compact` |
| `raw_text` | `false` | `--raw-text` | | Keep input lines that are not JSON as [plain text](formats.md#plain-text) |

### `[filter]`

What the keys do is explained in [Filtering](filtering.md).

| Key | Default | Flag |
|---|---|---|
| `min_status` | `0` | `--min-status N` |
| `min_latency_ms` | `0` | `--min-latency MS` |
| `min_severity` | `"trace"` | `--min-severity LEVEL` |
| `include_pattern` | `""` | `--include REGEX` |
| `exclude_pattern` | `""` | `--exclude REGEX` |
| `match_any` | `false` | `--match-any` |

### `[redact]`

Explained in [Secrets and personal data](redaction.md). `--no-redact` turns all of it off.

| Key | Default | Meaning |
|---|---|---|
| `emails` | `true` | Mask e-mail addresses |
| `bearer_tokens` | `true` | Mask bearer and basic credentials, JWTs, cookies |
| `api_keys` | `true` | Mask passwords, keys and tokens |
| `replacement` | `"[REDACTED]"` | What to put instead |
| `extra_keys` | `[]` | More names whose values are always masked |
| `allow_keys` | `[]` | Names whose values are never masked |

### `[retry]`

| Key | Default | Flag | Environment | Meaning |
|---|---|---|---|---|
| `max_retries` | `12` | | | Attempts of `ship` and `otlp`. `serve` retries an outage until it ends. |
| `base_backoff_ms` | `100` | | | First pause; it doubles each time |
| `max_backoff_ms` | `5000` | | | Longest pause |
| `dlq_path` | `""` | `--dlq DIR` | `CHVEIN_DLQ_PATH` | [Dead-letter directory](delivery.md#dead-letter-directory) |

### `[tail]`

Only `chvein serve` uses this section.

| Key | Default | Flag | Environment | Meaning |
|---|---|---|---|---|
| `files` | `[]` | `--tail FILE` | | Files or patterns to follow. The flag can be repeated and adds to the list. |
| `checkpoint_path` | `""` | `--checkpoint PATH` | `CHVEIN_CHECKPOINT_PATH` | Remember positions here |

## Defaults of ship and otlp

`ship` and `otlp` read the same file, but start from smaller batches in the most widely accepted format:

| Setting | `ship`, `otlp` | `serve` |
|---|---|---|
| `batch.format` | `json` | `rowbinary` |
| `batch.compression` | `gzip` | `lz4` |
| `batch.max_rows` | `10000` | `50000` |
| `batch.max_bytes` | `4194304` | `33554432` |
| `server.workers` | `1` | `0` |

For large files, `chvein ship big.log --format rowbinary --compression lz4 --batch-rows 50000 --workers 0` is the fastest combination in [our measurements](benchmarks.md).

## Commands

| Command | Does |
|---|---|
| `chvein serve` | Receives OTLP/HTTP and follows files until stopped |
| `chvein ship [FILE]` | Sends one file, or stdin with `-` |
| `chvein otlp FILE` | Sends one saved OTLP request |
| `chvein init` | Creates the table if it does not exist |
| `chvein dlq-replay DIR` | Sends [dead-letter](delivery.md#dead-letter-directory) batches again |
| `chvein check-config` | Validates and prints the configuration of `serve` |
| `chvein bench [FILE]` | Runs the pipeline without ClickHouse and prints its speed |

`chvein COMMAND --help` lists the flags of a command. Two of them exist only for `ship`: `--dry-run` parses and filters but sends nothing, and `--max-malformed-percent N` sets how many [malformed lines](formats.md#malformed-lines) are tolerated.

| Exit code | Meaning |
|---|---|
| 0 | Success |
| 1 | The work failed: input unreadable or too malformed, or logs not delivered |
| 2 | Wrong usage or invalid configuration |
