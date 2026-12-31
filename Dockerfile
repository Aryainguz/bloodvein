# syntax=docker/dockerfile:1
# Tiny production image for vein (~2.1 MiB binary on distroless cc-debian13:nonroot).
# Build the stripped binary first with: ./scripts/build-release.sh
# Then: docker build -t vein:latest .

FROM gcr.io/distroless/cc-debian13:nonroot

COPY bin/vein-generic /usr/local/bin/vein
COPY deploy/vein.toml.example /etc/vein/vein.toml

EXPOSE 4318
USER nonroot:nonroot
ENTRYPOINT ["/usr/local/bin/vein"]
CMD ["serve", "--config", "/etc/vein/vein.toml"]
