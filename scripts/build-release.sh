#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="${ROOT_DIR}/bin"
mkdir -p "${OUT_DIR}"

cd "${ROOT_DIR}"

echo "[1/3] Building vein-native (--release --lto=full)..."
blood build vein.main --release --lto=full -o "${OUT_DIR}/vein-native"
strip -s "${OUT_DIR}/vein-native"

echo "[2/3] Building vein-generic (BLOOD_CPU=generic --release --lto=full)..."
BLOOD_CPU=generic blood build vein.main --release --lto=full -o "${OUT_DIR}/vein-generic"
strip -s "${OUT_DIR}/vein-generic"

echo "[3/3] Building vein-small (--release --opt=s --lto=full)..."
blood build vein.main --release --opt=s --lto=full -o "${OUT_DIR}/vein-small"
strip -s "${OUT_DIR}/vein-small"

(
  cd "${OUT_DIR}"
  sha256sum vein-native vein-generic vein-small > SHA256SUMS
)

ls -lh "${OUT_DIR}/vein-native" "${OUT_DIR}/vein-generic" "${OUT_DIR}/vein-small" "${OUT_DIR}/SHA256SUMS"
cat "${OUT_DIR}/SHA256SUMS"
