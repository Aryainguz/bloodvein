#!/usr/bin/env bash
# Install the pinned Blood toolchain into ~/.blood after checking its SHA-256.
# This never runs a downloaded script; to upgrade, change the version and checksums together.
set -euo pipefail

VERSION="0.0.28"
case "$(uname -sm)" in
  "Linux x86_64") platform="linux-x86_64" sha="6722f48ec0407017595c0539682077132385607710f1657e3766884a6483365b" ;;
  "Linux aarch64") platform="linux-arm64" sha="657610f36a2c0b04148a651f2f1308f58ef304e11f2991a4b7e0ad2207db1bce" ;;
  "Darwin arm64") platform="macos-arm64" sha="67037f4b13d6e8eacfd9f320dac2a02f9f6fe393263bed06d02ba281db2d9ee1" ;;
  *) echo "Blood ${VERSION} has no build for $(uname -sm)" >&2; exit 1 ;;
esac

root="${HOME}/.blood"
dest="${root}/toolchains/v${VERSION}"
if [ ! -x "${dest}/blood" ]; then
  tmp="$(mktemp -d)"
  trap 'rm -rf "${tmp}"' EXIT
  curl -fsSL --proto '=https' --retry 3 -o "${tmp}/blood.tar.gz" \
    "https://github.com/anomalyco/blood/releases/download/v${VERSION}/blood-${VERSION}-${platform}.tar.gz"
  if command -v sha256sum >/dev/null; then sum="$(sha256sum "${tmp}/blood.tar.gz")"; else sum="$(shasum -a 256 "${tmp}/blood.tar.gz")"; fi
  if [ "${sum%% *}" != "${sha}" ]; then
    echo "checksum mismatch for blood-${VERSION}-${platform}: ${sum%% *}" >&2
    exit 1
  fi
  mkdir -p "${tmp}/x" "${root}/toolchains"
  tar -xzf "${tmp}/blood.tar.gz" -C "${tmp}/x"
  rm -rf "${dest}"
  mv "$(dirname "$(find "${tmp}/x" -maxdepth 2 -name blood -type f | head -1)")" "${dest}"
fi
mkdir -p "${root}/bin"
ln -sfn "toolchains/v${VERSION}" "${root}/default"
ln -sfn ../default/blood "${root}/bin/blood"
ln -sfn ../default/blood-dev "${root}/bin/blood-dev"
"${root}/bin/blood" --version
echo "Add it to your PATH: export PATH=\"\$HOME/.blood/bin:\$PATH\""
