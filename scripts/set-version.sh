#!/usr/bin/env bash
# Point every download link and image tag at a release:  scripts/set-version.sh v0.2.0-alpha
# With --check, only verify that they all name the same one. History (CHANGELOG, release notes) is left alone.
set -euo pipefail
cd "$(dirname "$0")/.."

files=(README.md docs/getting-started.md docs/operations.md deploy/docker-compose.yml deploy/clickhouse-cloud/compose.yml deploy/k8s-daemonset.yaml)
pattern='(chvein:|CHVEIN_VERSION:-|releases/download/)v[0-9]+\.[0-9]+\.[0-9]+(-[a-z0-9.]+)?'

if [ "${1:-}" = --check ]; then
  found="$(grep -ohE "$pattern" "${files[@]}" | grep -oE 'v[0-9].*' | sort -u)"
  if [ "$(wc -l <<<"$found")" -ne 1 ]; then
    echo "more than one version is mentioned: ${found//$'\n'/ }" >&2
    exit 1
  fi
  echo "all links use $found"
elif [[ "${1:-}" =~ ^v[0-9]+\.[0-9]+\.[0-9]+(-[a-z0-9.]+)?$ ]]; then
  for f in "${files[@]}"; do
    sed -E "s#${pattern}#\\1$1#g" "$f" > "$f.tmp" && cat "$f.tmp" > "$f" && rm "$f.tmp"
  done
  "$0" --check
else
  echo "usage: $0 vX.Y.Z[-suffix] | --check" >&2
  exit 2
fi
