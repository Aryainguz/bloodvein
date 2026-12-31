# Input formats

| Input | How | Formats |
|---|---|---|
| OTLP/HTTP | `chvein serve`, `POST /v1/logs` | Protobuf or JSON, plain or gzip |
| Files, followed | `chvein serve --tail PATH` | JSON lines, Docker `json-file`, Kubernetes CRI, plain text |
| A file or pipe, once | `chvein ship FILE`, `... \| chvein ship -` | same as files |
| A saved OTLP request | `chvein otlp FILE` | same as OTLP/HTTP |

You do not declare a format. chvein looks at each line.

## JSON lines

One JSON object per line. Any object works; field names are matched to columns like this, and the first name that is present wins:

| Column | Field names, best first | Accepted values |
|---|---|---|
| `Body` | `msg`, `message`, `event`, `log`, `body` | string, number or boolean |
| `Timestamp` | `ts`, `time`, `timestamp`, `@timestamp`, `t`, `time_iso8601`, `time_local` | RFC 3339 and close relatives, nginx `time_local`, Unix time in seconds, ms, µs or ns |
| `SeverityText`, `SeverityNumber` | `level`, `severity`, `lvl`, `log.level` | names such as `warn`, `WARNING`, `err`, `critical`; numbers 10 to 60 from pino and bunyan |
| `ServiceName` | `service`, `service.name`, `service_name`, `app`, then a plain `logger` name | string |
| `TraceId` | `trace_id`, `traceId`, `trace.id` | string |
| `SpanId` | `span_id`, `spanId`, `span.id` | string |

Three more fields can be [filtered](filtering.md) on, and are stored as attributes under their OpenTelemetry names:

| Field | Stored in `LogAttributes` as |
|---|---|
| `status` | `http.response.status_code` |
| `latency_ms` | `http.server.duration_ms` |
| `path` | `url.path` |

Everything else becomes an entry in `LogAttributes`: strings as they are, nested objects and arrays as JSON text. A field whose value does not fit its column is kept as an attribute too, so no data disappears.

Defaults: no time means the time chvein read the line, no level means `INFO`, no message means the whole object becomes the body.

For example, this line from pino

```json
{"level":50,"time":1767170400123,"pid":7,"msg":"payment failed","err":{"code":"E42"}}
```

is stored as

| Column | Value |
|---|---|
| `Timestamp` | `2025-12-31 08:40:00.123000000` |
| `SeverityText` | `ERROR` |
| `Body` | `payment failed` |
| `LogAttributes` | `{'pid':'7','err':'{"code":"E42"}'}` |

## Container logs

Docker's `json-file` lines and Kubernetes CRI lines are unwrapped first. What the application printed is then read as JSON if it is JSON, and kept as text if it is not. Long lines that the runtime split are joined again. The stream is kept as the attribute `log.iostream`.

```text
2026-01-02T03:04:05.123456789Z stderr F {"level":"error","msg":"payment failed"}
```

## Plain text

A line that is not JSON counts as malformed, because in a JSON log it usually means something went wrong. With `--raw-text` (`[batch] raw_text = true`) such lines are kept instead: the line becomes the body of an `INFO` record. Text inside container logs is always kept.

## Malformed lines

Without `--raw-text`, these are malformed: lines that are not a JSON object, and lines over 1 MiB (in every mode).

- They are counted in the summary and in `chvein_rows_malformed_total`.
- With `--dlq DIR` they are saved, with secrets masked, as `malformed-*.rejected`. Fix them and `chvein ship` that file.
- `chvein ship` still delivers the good lines, but exits with code 1 if more than 10% of the lines were malformed. Change that with `--max-malformed-percent N`.

## Following files

`--tail` can be repeated, and takes `*` and `?` within a path component: `--tail '/var/log/pods/*/*/*.log'`. New files that match are picked up while chvein runs.

- A file is read from its start, or from the saved position if `--checkpoint` is set.
- Renamed (`logrotate`), truncated (`copytruncate`) and symlinked files are handled. After a rename chvein finishes the old file first, including rotations that happened while it was not running, as long as the old file is still in the same directory and not compressed.
- With `copytruncate`, lines written between logrotate's copy and its truncate are lost. That is a property of `copytruncate`; prefer renaming.

## OTLP

`POST /v1/logs` takes `application/x-protobuf` and `application/json`, optionally with `Content-Encoding: gzip`. Resource, scope and log attributes go to `ResourceAttributes`, `ScopeAttributes` and `LogAttributes`. Attribute values that are arrays or maps are stored as JSON text.

- No event time: the observed time is used, then the time of arrival.
- Filters read the status from `http.response.status_code` or `http.status_code`, the latency from `http.server.duration_ms` or `latency_ms`, and the path from `url.path` or `http.target`.
- A request over 16 MiB after decompression gets `413`. Change it with `max_body_bytes`.

## Table layouts

| `--schema` | Columns | Use it for |
|---|---|---|
| `clickstack` (default) | the 16 columns of the OpenTelemetry Collector's ClickHouse exporter | HyperDX, Grafana, anything that knows `otel_logs` |
| `compact` | 11 columns, with `StatusCode`, `LatencyMs` and `Path` as real columns and attributes as one JSON string | your own queries on request logs |

`chvein init` or `--create-table` creates the table if it does not exist. The DDL of the default layout is in [`schema/clickstack_otel_logs.sql`](../schema/clickstack_otel_logs.sql). Your table may have extra columns with defaults.
