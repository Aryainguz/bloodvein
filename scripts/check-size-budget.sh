#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BASELINE="${ROOT_DIR}/scripts/size-baseline.json"
BIN_DIR="${1:-${ROOT_DIR}/bin}"

python3 - "${BASELINE}" "${BIN_DIR}" <<'PYEOF'
import json, os, sys

baseline_path, bin_dir = sys.argv[1], sys.argv[2]
with open(baseline_path) as f:
    cfg = json.load(f)

max_pct = cfg["max_growth_pct"]
lines = [
    "### Binary Size Budget Report",
    "",
    f"Max allowed growth over committed baseline: **+{max_pct}%**",
    "",
    "| Binary | Baseline | Actual | Delta | Status |",
    "|---|---:|---:|---:|---|",
]

failed = False
for name, base_bytes in cfg["binaries"].items():
    p = os.path.join(bin_dir, name)
    if not os.path.isfile(p):
        lines.append(f"| `{name}` | {base_bytes:,} B | MISSING | — | FAIL |")
        failed = True
        continue
    actual = os.path.getsize(p)
    delta_pct = ((actual - base_bytes) / base_bytes) * 100.0
    ok = delta_pct <= max_pct
    if not ok:
        failed = True
    status = "PASS" if ok else f"FAIL (> +{max_pct}%)"
    lines.append(
        f"| `{name}` | {base_bytes / (1024*1024):.2f} MiB ({base_bytes:,} B) "
        f"| {actual / (1024*1024):.2f} MiB ({actual:,} B) | {delta_pct:+.2f}% | {status} |"
    )

report = "\n".join(lines) + "\n"
print(report)
summary = os.environ.get("GITHUB_STEP_SUMMARY")
if summary:
    with open(summary, "a") as f:
        f.write(report)

if failed:
    sys.exit(1)
PYEOF
