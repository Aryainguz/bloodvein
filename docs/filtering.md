# Filtering

Filters drop records before they are sent, so they cost neither network nor storage. By default nothing is filtered.

| Flag | `[filter]` key | Keeps a record if |
|---|---|---|
| `--min-severity LEVEL` | `min_severity` | its severity is at least `debug`, `info`, `warn`, `error` or `fatal`; `trace` keeps everything |
| `--min-status N` | `min_status` | its HTTP status is at least N |
| `--min-latency MS` | `min_latency_ms` | its latency is at least MS milliseconds |
| `--include REGEX` | `include_pattern` | the body, path or service name matches |
| `--exclude REGEX` | `exclude_pattern` | neither the body nor the path matches |

## How they combine

1. `--exclude` always wins.
2. Of the others, **all** that you set must match.
3. With `--match-any` (`match_any = true`), **one** of them is enough.

Failed or slow requests, plus every error, without health checks:

```bash
chvein serve --min-status 400 --min-latency 500 --min-severity error --match-any --exclude '/healthz'
```

The same in a file:

```toml
[filter]
min_status = 400
min_latency_ms = 500
min_severity = "error"
match_any = true
exclude_pattern = "/healthz"
```

## Things to know

- A record without a status, latency or severity does not pass a minimum for it.
- Patterns match anywhere in the text and are case-sensitive. Write `(?i)error` to ignore case. An invalid pattern stops chvein at startup with exit code 2.
- Filters see the text **after** [masking](redaction.md). `--include 'alice@example.com'` matches nothing unless e-mail masking is off.
- Where status, latency and path come from depends on the input, see [Input formats](formats.md).
- Dropped records are counted in `chvein_rows_dropped_total` and in the summary of `chvein ship`.

Try a filter without sending anything: `chvein ship app.log --dry-run --min-severity warn` prints how many lines matched.
