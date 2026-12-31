# syntax=docker/dockerfile:1
# Tiny production image for chvein (~2.1 MiB binary on distroless cc-debian13:nonroot).
# Build the stripped binary first with: ./scripts/build-release.sh
# Then: docker build -t chvein:latest .

FROM gcr.io/distroless/cc-debian13:nonroot

COPY bin/chvein-generic /usr/local/bin/chvein
COPY deploy/chvein.toml.example /etc/chvein/chvein.toml

EXPOSE 4318
USER nonroot:nonroot
ENTRYPOINT ["/usr/local/bin/chvein"]
CMD ["serve", "--config", "/etc/chvein/chvein.toml"]
