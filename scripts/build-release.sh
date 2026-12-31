#!/usr/bin/env bash
# Build the two portable, stripped release binaries into bin/. Linux only.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p bin

export BLOOD_CPU=generic   # any CPU of the architecture, not just this machine's
blood build chvein.main --release --lto=full -o bin/chvein-generic
blood build chvein.main --release --lto=full --opt=s -o bin/chvein-small
strip -s bin/chvein-generic bin/chvein-small
ls -l bin/chvein-generic bin/chvein-small
