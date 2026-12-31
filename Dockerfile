# syntax=docker/dockerfile:1
# Production image for chvein (~2.9 MiB generic x86_64 binary on distroless cc-debian13:nonroot).
# Build the stripped binary first with: ./scripts/build-release.sh
# Then: docker build -t chvein:v0.1.1-alpha .

FROM debian:bookworm-slim AS state-dirs
RUN mkdir -p /state/dlq && chown -R 65532:65532 /state

FROM gcr.io/distroless/cc-debian13:nonroot

COPY bin/chvein-generic /usr/local/bin/chvein
COPY deploy/chvein.toml.example /etc/chvein/chvein.toml
COPY --from=state-dirs --chown=65532:65532 /state /state

EXPOSE 4318
USER nonroot:nonroot
ENTRYPOINT ["/usr/local/bin/chvein"]
CMD ["serve", "--config", "/etc/chvein/chvein.toml"]
