# syntax=docker/dockerfile:1
# The benchmark tools in one image; see bench/compose.yml. The chvein binary comes from ../Dockerfile.
FROM debian:13-slim AS tools
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl git python3 time \
  && rm -rf /var/lib/apt/lists/*
ARG TARGETARCH
RUN set -eu; mkdir -p /tools /tmp/v /tmp/o; \
  case "$TARGETARCH" in \
    amd64) v=x86_64 vsum=d84f6c3bf3faa3e07ab9af4149ebf68428ec062d197851078070a87d3895615b \
           osum=d18d46290e760f6bdd3bed1a5d867e3431609532f429976d70082f37418872b8 ;; \
    arm64) v=aarch64 vsum=608693a8282198e7949cda0b3ac4ed0a81442dfc38e0271e71f384f10351d2e2 \
           osum=2d5c09d39b8bfb3d5d86c6d5646388ffbd59c08262129e1efa0e24a969ee14ad ;; \
  esac; \
  curl -fsSL -o /tmp/v.tgz "https://github.com/vectordotdev/vector/releases/download/v0.64.0/vector-0.64.0-${v}-unknown-linux-gnu.tar.gz"; \
  curl -fsSL -o /tmp/o.tgz "https://github.com/open-telemetry/opentelemetry-collector-releases/releases/download/v0.167.0/otelcol-contrib_0.167.0_linux_${TARGETARCH}.tar.gz"; \
  printf '%s  /tmp/v.tgz\n%s  /tmp/o.tgz\n' "$vsum" "$osum" | sha256sum -c; \
  tar -xzf /tmp/v.tgz -C /tmp/v; tar -xzf /tmp/o.tgz -C /tmp/o; \
  mv "$(find /tmp/v -type f -path '*/bin/vector')" /tmp/o/otelcol-contrib /tools/; rm -rf /tmp/v* /tmp/o*
ENV PYTHONDONTWRITEBYTECODE=1 CHVEIN_BIN=/tools/chvein BENCH_TOOLS_DIR=/tools BENCH_BASELINES_DIR=/tools \
  BENCH_DATA_DIR=/tmp/data BENCH_OUT_DIR=/repo/bench/results-local
ENTRYPOINT ["python3", "/repo/bench/run.py"]

FROM tools AS quick
COPY --from=chvein /usr/local/bin/chvein /tools/chvein

FROM golang:1.27-trixie AS go
WORKDIR /src
COPY bench/baselines/go_shipper .
RUN go build -trimpath -ldflags "-s -w" -o /out/go_shipper . \
  && go build -trimpath -ldflags "-s -w" -tags tuned -o /out/go_shipper_tuned .

FROM rust:1-slim-trixie AS rust
WORKDIR /src
COPY bench/baselines/rust_shipper .
RUN mkdir /out && cargo build --release --locked && cp target/release/rust_shipper /out/rust_shipper \
  && cargo build --release --locked --features tuned && cp target/release/rust_shipper /out/rust_shipper_tuned

FROM quick AS full
COPY --from=go /out/ /tools/
COPY --from=rust /out/ /tools/
