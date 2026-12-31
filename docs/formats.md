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
| `Timestamp` | `ts`, `time`, `timestamp`, `@timestamp`, `t`, `time_iso8601`, `time_local` | RFC 3339, `YYYY-MM-DD HH:MM:SS` with an optional fraction after `.` or `,`, nginx `time_local`, Unix time in seconds, ms, µs or ns. Without an offset it is read as UTC. |
| `SeverityText`, `SeverityNumber` | `level`, `severity`, `lvl`, `log.level` | names such as `warn`, `WARNING`, `err`, `critical`; numbers from pino and bunyan, 10 (trace) to 69 (fatal) |
| `ServiceName` | `service`, `service.name`, `service_name`, `app`, then `logger` if it is a plain name | string; `logger` is also kept as an attribute |
| `TraceId` | `trace_id`, `traceId`, `trace.id` | string |
| `SpanId` | `span_id`, `spanId`, `span.id` | string |

Three more fields can be [filtered](filtering.md) on. The `compact` table has columns for them; in the default table they are attributes with their OpenTelemetry names:

| Field | Stored in `LogAttributes` as |
|---|---|
| `status` | `http.response.status_code` |
| `latency_ms` | `http.server.duration_ms` |
| `path` | `url.path` |

Everything else becomes an entry in `LogAttributes`: strings as they are, nested objects and arrays as JSON text. A field whose value does not fit its column is kept as an attribute too, so no data disappears.

Defaults: without a usable time, the time from the container log is used, else the time chvein read the line. No level means `INFO`. No message means the whole object becomes the body, as JSON.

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

These lines are malformed:

- lines that are not a JSON object, unless `--raw-text` is set
- empty objects, and objects with nothing but the optional fields `ts`, `level`, `service`, `trace_id`, `status`, `latency_ms`, `user_email` and `path`
- lines over 1 MiB, in every mode

What happens to them:

- They are counted in the summary and in `chvein_rows_malformed_total`.
- With `--dlq DIR` they are saved, with secrets masked, as `malformed-*.rejected`. Fix them and `chvein ship` that file.
- `chvein ship` still delivers the good lines, but exits with code 1 if more than 10% of the lines were malformed. Change that with `--max-malformed-percent N`.

## Following files

`--tail` can be repeated, and takes patterns: `--tail '/var/log/pods/*/*/*.log'`. Quote them, so that the shell does not expand them. New files that match are picked up while chvein runs.

- `*` and `?` work in any part of the path. They never match a `/` or a leading dot. `**`, `[]` and `{}` have no special meaning.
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

