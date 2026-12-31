# syntax=docker/dockerfile:1
# By default this compiles chvein from source, so `docker build .` needs nothing but Docker.
# Releases package the binary that CI already tested: --build-arg BINARY=prebuilt, with
# dist/linux-<arch>/chvein in the build context.
ARG BINARY=source

FROM debian:13-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979 AS source
RUN apt-get update && apt-get install -y --no-install-recommends binutils ca-certificates clang curl git lld \
  && rm -rf /var/lib/apt/lists/*
COPY scripts/install-blood.sh /tmp/
RUN /tmp/install-blood.sh
WORKDIR /src
COPY workspace.blood package.lock ./
COPY app app
COPY pkg pkg
RUN BLOOD_CPU=generic /root/.blood/bin/blood build chvein.main --release --lto=full -o /chvein && strip -s /chvein

FROM scratch AS prebuilt
ARG TARGETARCH
COPY dist/linux-${TARGETARCH}/chvein /chvein

FROM ${BINARY} AS binary

# Runs on the build machine, so a multi-arch build needs no emulation.
FROM --platform=$BUILDPLATFORM debian:13-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979 AS state
RUN mkdir -p /state/dlq

FROM gcr.io/distroless/cc-debian13:nonroot@sha256:147226966a55b5d45e282d5c504872f2b0abcc2ef2a3a7eba44f8e175f872bdd
COPY --from=binary --chmod=0755 /chvein /usr/local/bin/chvein
COPY deploy/docker/chvein.toml /etc/chvein/chvein.toml
COPY --from=state --chown=65532:65532 /state /state
EXPOSE 4318
USER nonroot:nonroot
ENTRYPOINT ["/usr/local/bin/chvein"]
CMD ["serve", "--config", "/etc/chvein/chvein.toml"]
