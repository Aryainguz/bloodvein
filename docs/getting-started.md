# Getting started

chvein receives logs (OpenTelemetry over HTTP, or files and pipes), masks secrets, filters, and inserts them into ClickHouse in batches. It is a single binary of about 3.4 MiB that needs nothing but glibc.

## Try it in one command

You need Docker. This starts ClickHouse with the HyperDX UI, chvein, and a small app that sends logs with the OpenTelemetry SDK:

```bash
git clone https://github.com/Aryainguz/chvein.git && cd chvein
docker compose -f deploy/docker-compose.yml up
```

Open <http://localhost:8080>. HyperDX shows the logs as they arrive. The sample app logs e-mail addresses, bearer tokens and API keys on purpose: they arrive as `[REDACTED]`.

The UI image is large, so the first start mostly waits for the download. If the chvein image of this version is not published, Compose compiles it from the checkout, which takes a few minutes more. To always run your own checkout:

```bash
docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.build.yml up --build
```

To remove everything again:

```bash
docker compose -f deploy/docker-compose.yml down -v
```

## Install

**Linux x86_64 or arm64.** Download the binary from the release and check it:

```bash
arch=$(uname -m)   # x86_64 or aarch64
base=https://github.com/Aryainguz/chvein/releases/download/v0.2.0-alpha
curl -fLO "$base/chvein-linux-$arch" -fLO "$base/SHA256SUMS"
sha256sum --check --ignore-missing SHA256SUMS
sudo install -m 0755 "chvein-linux-$arch" /usr/local/bin/chvein
chvein --version
```

It does not run on Alpine, which has musl instead of glibc.

**Docker**, also on macOS and Windows:

```bash
docker run --rm ghcr.io/aryainguz/chvein:v0.2.0-alpha --version
```

**From source** on Linux. The compiler, Blood 0.0.28, is pre-alpha, so the script installs that exact version and checks its SHA-256:

```bash
sudo apt-get install -y binutils clang curl git lld
./scripts/install-blood.sh && export PATH="$HOME/.blood/bin:$PATH"
BLOOD_CPU=generic blood build chvein.main --release --lto=full -o bin/chvein
```

On macOS the source type-checks, but Blood 0.0.28 cannot link it (undefined symbol `_inline-asm`). Use `docker build -t chvein .`, which compiles inside a container.

## Send logs

The examples need a ClickHouse on `http://127.0.0.1:8123`. For a disposable one:

```bash
docker run -d --name clickhouse -p 127.0.0.1:8123:8123 -e CLICKHOUSE_SKIP_USER_SETUP=1 clickhouse/clickhouse-server:26.11
```

### From an OpenTelemetry SDK or Collector

Start the gateway:

```bash
chvein serve --create-table
```

It listens on `127.0.0.1:4318`, the standard OTLP/HTTP port. Point any SDK at it:

```bash
export OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318
export OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf
export OTEL_LOGS_EXPORTER=otlp OTEL_TRACES_EXPORTER=none OTEL_METRICS_EXPORTER=none
export OTEL_SERVICE_NAME=my-app
```

chvein takes logs only, over HTTP only. gRPC on port 4317, traces and metrics need the OpenTelemetry Collector.

Without an SDK, `curl` does as well:

```bash
curl http://127.0.0.1:4318/v1/logs -H 'Content-Type: application/json' -d '{"resourceLogs":[{
  "resource":{"attributes":[{"key":"service.name","value":{"stringValue":"demo"}}]},
  "scopeLogs":[{"logRecords":[{"severityText":"ERROR","severityNumber":17,
    "body":{"stringValue":"checkout failed for alice@example.com api_key=sk_live_12345"}}]}]}]}'
```

### From a program's output

```bash
my-app 2>&1 | chvein ship - --create-table --raw-text
```

JSON lines from pino, structlog, zap, logback and similar loggers need no settings, see [Input formats](formats.md). `--raw-text` also keeps lines that are not JSON.

### From files

```bash
chvein ship app.log                                                   # once
chvein serve --tail '/var/log/my-app/*.log' --checkpoint state.json   # follow, survive restarts and rotation
```

## Look at the result

```bash
curl http://127.0.0.1:8123 -d "SELECT Timestamp, ServiceName, SeverityText, Body FROM otel_logs ORDER BY Timestamp DESC LIMIT 5 FORMAT Vertical"
```

The table has the 16 columns the OpenTelemetry Collector's ClickHouse exporter writes, so HyperDX, Grafana and existing queries work on it.

## Next

- [Secrets and personal data](redaction.md): what is masked by default, and what is not
- [Configuration](configuration.md): every setting
- [Delivery and reliability](delivery.md): what happens when ClickHouse is down
- [Operations](operations.md): systemd, Kubernetes, metrics, troubleshooting
