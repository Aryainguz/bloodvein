#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="${ROOT_DIR}/bin"
mkdir -p "${OUT_DIR}"

cd "${ROOT_DIR}"

echo "[1/3] Building chvein-native (--release --lto=full)..."
blood build chvein.main --release --lto=full -o "${OUT_DIR}/chvein-native"
strip -s "${OUT_DIR}/chvein-native"

echo "[2/3] Building chvein-generic (BLOOD_CPU=generic --release --lto=full)..."
BLOOD_CPU=generic blood build chvein.main --release --lto=full -o "${OUT_DIR}/chvein-generic"
strip -s "${OUT_DIR}/chvein-generic"

echo "[3/3] Building chvein-small (BLOOD_CPU=generic --release --opt=s --lto=full)..."
BLOOD_CPU=generic blood build chvein.main --release --opt=s --lto=full -o "${OUT_DIR}/chvein-small"
strip -s "${OUT_DIR}/chvein-small"

(
  cd "${OUT_DIR}"
  sha256sum chvein-native chvein-generic chvein-small > SHA256SUMS
)

ls -lh "${OUT_DIR}/chvein-native" "${OUT_DIR}/chvein-generic" "${OUT_DIR}/chvein-small" "${OUT_DIR}/SHA256SUMS"
cat "${OUT_DIR}/SHA256SUMS"
