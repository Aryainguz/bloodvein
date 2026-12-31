#!/usr/bin/env python3
"""Print written release notes for a tag, falling back to its CHANGELOG entry."""
from pathlib import Path
import sys

tag = sys.argv[1]
notes = Path("docs/release-notes") / f"{tag}.md"
if notes.is_file():
    sys.stdout.write(notes.read_text())
    sys.exit(0)

out = []
active = False
for line in Path("CHANGELOG.md").read_text().splitlines():
    if line.startswith("## "):
        if active:
            break
        active = line.startswith(f"## [{tag}]")
        continue
    if active:
        out.append(line)
if not any(line.strip() for line in out):
    sys.exit(f"No release notes or CHANGELOG entry for {tag}")

print("chvein is a single-binary log gateway that sends OTLP/HTTP and NDJSON logs to ClickHouse.\n")
print("\n".join(out))
