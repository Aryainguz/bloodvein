#!/usr/bin/env python3
"""Turn bench/*.csv into everything that quotes a benchmark number.

    python3 bench/render.py           # rewrite the chart, tables, site data and page metadata
    python3 bench/render.py --check   # CI: fail if any of them does not match the CSVs

Nothing outside the CSVs and the generated blocks should state a benchmark number.
"""
import csv
import html
import json
import os
import re
import sys

BENCH = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BENCH)
ORDER = ["10k", "100k", "1M", "5M"]
KINDS = [("chvein", "chvein"), ("OTel", "otel"), ("Vector", "vector"), ("Go", "go"), ("Rust", "rust")]

# The CSVs published with v0.1.x have no provenance columns. This is what is known about them.
LEGACY = ("Measured on 2026-12-31 on an Intel Xeon (8 vCPU, 15 GiB RAM, Debian 13) with ClickHouse 27.1.1, median of 3 runs. "
          "The chvein binaries were development builds made before v0.1.1-alpha ({sizes}), "
          "not the release download, and have not been rerun yet.")


def read(d, name):
    path = os.path.join(d, name)
    if not os.path.exists(path):
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def norm(r, workload):
    """One row shape for every CSV, whatever its column names."""
    name = r.get("collector") or r["implementation"]
    name = re.sub(r"^OTelCol Contrib", "OTel Collector Contrib", name)
    size = r.get("scale") or r["dataset"]
    return {
        "workload": workload, "size": size, "name": name, "kind": next(k for p, k in KINDS if name.startswith(p)),
        "logs": int(r.get("rows") or r["input_lines"]), "medianMs": float(r["median_ms"]), "minMs": float(r["min_ms"]),
        "maxMs": float(r["max_ms"]), "rowsPerSec": int(r.get("rows_per_sec") or r["rows_per_s"]),
        "cpuSec": float(r.get("cpu_sec") or r["cpu_s"]), "peakRssMib": float(r["peak_rss_mib"]),
        "binMib": float(r["bin_mib"]), "verified": int(r["ch_rows_verified"]), "sustained": None, "allRows": False,
    }


def load(d):
    otlp = [norm(r, "otlp") for r in read(d, "results_otlp_protobuf.csv")]
    ndjson = [norm(r, "ndjson") for f in ("results_live_matrix.csv", "results_live_collectors.csv") for r in read(d, f)]
    for rows in (otlp, ndjson):
        rows.sort(key=lambda r: (ORDER.index(r["size"]), [k for _, k in KINDS].index(r["kind"])))
        for r in rows:
            # (rows2 - rows1) / (time2 - time1) cancels process startup and batch timers.
            small = next((s for s in rows if s["name"] == r["name"] and s["size"] == "100k"), None)
            if small and r["logs"] > small["logs"] and r["medianMs"] > small["medianMs"]:
                r["sustained"] = int((r["logs"] - small["logs"]) / (r["medianMs"] - small["medianMs"]) * 1000)
            # An implementation that did not filter inserts more rows than the others.
            r["allRows"] = r["verified"] > min(s["verified"] for s in rows if s["size"] == r["size"])
    raw = read(d, "results_otlp_protobuf.csv") + read(d, "results_live_matrix.csv")
    return {"otlp": otlp, "ndjson": ndjson, "workers": read(d, "results_worker_scaling.csv"),
            "batch": read(d, "results_batch_sweep.csv"), "prov": next((r for r in raw if r.get("git_commit")), None)}


def pick(rows, size, kind, *words, no=()):
    return next((r for r in rows if r["size"] == size and r["kind"] == kind
                 and all(w in r["name"] for w in words) and not any(w in r["name"] for w in no)), None)


def headline(d):
    """chvein with redaction on, and the OTel Collector, on the largest OTLP run."""
    size = max((r["size"] for r in d["otlp"]), key=ORDER.index)
    return pick(d["otlp"], size, "chvein", no=("no-redact",)), pick(d["otlp"], size, "otel")


def versus(ours, theirs, more="more"):
    """'3.0x less', or 'more' when it is: a rerun must not be able to publish a false claim."""
    return f"{theirs / ours:.1f}x less" if theirs >= ours else f"{ours / theirs:.1f}x {more}"


def provenance(d):
    p = d["prov"]
    if p:
        runs = f"median of {p['runs']} runs" if int(p.get("runs") or 1) > 1 else "single run"
        return (f"Measured on {p['date_utc'][:10]} on {p['cpu']} ({p['os']}) with ClickHouse {p['clickhouse_version']}, {runs}, "
                f"chvein commit {p['git_commit'][:12]}.")
    sizes = " and ".join(f"{s:g} MiB for {w}" for w, s in
                         [(w, max(r["binMib"] for r in d[k] if r["kind"] == "chvein" and "generic" not in r["name"]))
                          for w, k in (("OTLP", "otlp"), ("NDJSON", "ndjson"))])
    return LEGACY.format(sizes=sizes)


# --- Text -------------------------------------------------------------------

def cells(r):
    return [r["name"] + ("†" if r["allRows"] else ""), f"{r['cpuSec']:.2f} s", f"{r['peakRssMib']:,.0f} MiB",
            f"{r['sustained']:,}" if r["sustained"] else "–", f"{r['medianMs']:,.0f} ms", f"{r['binMib']:.1f} MiB"]


HEAD = ["", "CPU time", "Peak memory", "Sustained rows/s", "Wall time", "Binary"]


def md_table(rows, first):
    out = ["| " + " | ".join([first] + HEAD[1:]) + " |", "|---|" + "---:|" * (len(HEAD) - 1)]
    for r in rows:
        c = cells(r)
        out.append("| " + " | ".join(f"**{x}**" if r["kind"] == "chvein" and i < 3 else x for i, x in enumerate(c)) + " |")
    return "\n".join(out)


def console(d):
    """The table bench/run.py prints at the end."""
    d, out = load(d), []
    for key, title in (("otlp", "OTLP/HTTP protobuf -> ClickHouse"), ("ndjson", "NDJSON file -> filter, redact -> ClickHouse")):
        if not d[key]:
            continue
        size = max((r["size"] for r in d[key] if r["kind"] in ("chvein", "otel")), key=ORDER.index)
        size = "1M" if size == "5M" else size
        table = [HEAD] + [cells(r) for r in d[key] if r["size"] == size]
        w = [max(len(row[i]) for row in table) for i in range(len(HEAD))]
        out.append(f"{title}, {size} logs")
        out += ["  " + "  ".join(c.ljust(w[i]) if i == 0 else c.rjust(w[i]) for i, c in enumerate(row)) for row in table]
        ours = pick(d[key], size, "chvein", no=("no-redact",))
        theirs = pick(d[key], size, "otel")
        if ours and theirs and size == "1M":  # at 10k the Collector's startup dominates
            out.append(f"  chvein, redaction on: {versus(ours['cpuSec'], theirs['cpuSec'])} CPU and "
                       f"{versus(ours['peakRssMib'], theirs['peakRssMib'])} memory than the OTel Collector")
        out.append("")
    return "\n".join(out)


def readme(d):
    ours, theirs = headline(d)
    return f"""![CPU time and peak memory for 1M logs: chvein, OTel Collector, Vector and simple Go and Rust shippers](docs/benchmarks.svg)

Shipping {ours['size']} OpenTelemetry logs into ClickHouse **with redaction on**, chvein used **{versus(ours['cpuSec'], theirs['cpuSec'])} CPU** and **{versus(ours['peakRssMib'], theirs['peakRssMib'])} memory** than the OpenTelemetry Collector, which did not redact.

{md_table([r for r in d['otlp'] if r['size'] == ours['size']], ours['size'] + ' OTLP/HTTP logs, 8 senders')}

{provenance(d)}"""


def results(d):
    out = [provenance(d), ""]
    out += ["### OTLP/HTTP protobuf + gzip into the 16-column `otel_logs` table", ""]
    for size in ORDER:
        rows = [r for r in d["otlp"] if r["size"] == size]
        if rows:
            out += [md_table(rows, f"{size} logs"), ""]
    out += ["### NDJSON file, filter and redact, into the 11-column compact table", ""]
    for size in ORDER:
        rows = [r for r in d["ndjson"] if r["size"] == size]
        if rows:
            out += [md_table(rows, f"{size} logs"), ""]
    if any(r["allRows"] for r in d["ndjson"]):
        out += ["† Ran without a filter or redaction in these runs, so it inserted every row, about 1.8 times as many as the others. "
                "The current harness gives it the same filter and redaction.", ""]
    if d["workers"]:
        out += ["### `chvein ship --workers`, 1M NDJSON logs, RowBinary+LZ4", "",
                "| Target | Workers | Wall time | Rows/s | CPU time | Peak memory |", "|---|---:|---:|---:|---:|---:|"]
        out += [f"| {'ClickHouse' if r['mode'] == 'live-ch' else 'dry run'} | {r['workers']} | {float(r['median_ms']):,.0f} ms | "
                f"{int(r['rows_per_sec']):,} | {float(r['cpu_sec']):.2f} s | {float(r['peak_rss_mib']):,.0f} MiB |" for r in d["workers"]]
        out.append("")
    if d["batch"]:
        out += ["### Batch size, 1M NDJSON logs", "",
                "| Rows per batch | Format | Wall time | Rows/s | CPU time | Peak memory |", "|---:|---|---:|---:|---:|---:|"]
        out += [f"| {int(r['batch_rows']):,} | {r['format']}+{r['compression']} | {float(r['median_ms']):,.0f} ms | "
                f"{int(r['rows_per_sec']):,} | {float(r['cpu_sec']):.2f} s | {float(r['peak_rss_mib']):,.0f} MiB |" for r in d["batch"]]
    return "\n".join(out).rstrip()


def meta(d):
    ours, theirs = headline(d)
    text = html.escape(
        f"What can a pre-alpha language do against the OpenTelemetry Collector? A log gateway for ClickHouse in one "
        f"{ours['binMib']:.1f} MiB binary: {versus(ours['cpuSec'], theirs['cpuSec'])} CPU and "
        f"{versus(ours['peakRssMib'], theirs['peakRssMib'])} memory on {ours['size']} logs, with redaction on. Rerun it yourself.")
    return "\n".join(f'    <meta {attr}="{name}" content="{text}" />' for attr, name in
                     (("name", "description"), ("property", "og:description"), ("name", "twitter:description")))


def site_data(d):
    ours, theirs = headline(d)
    data = {
        "PROVENANCE": provenance(d),
        "HEADLINE": {"size": ours["size"], "chvein": ours, "otel": theirs,
                     "cpu": versus(ours["cpuSec"], theirs["cpuSec"]), "memory": versus(ours["peakRssMib"], theirs["peakRssMib"])},
        "OTLP": d["otlp"], "NDJSON": [r for r in d["ndjson"] if r["size"] != "10k"],
        "WORKERS": [{"mode": r["mode"], "workers": int(r["workers"]), "rowsPerSec": int(r["rows_per_sec"]),
                     "cpuSec": float(r["cpu_sec"]), "peakRssMib": float(r["peak_rss_mib"])} for r in d["workers"]],
    }
    types = {"PROVENANCE": "string", "HEADLINE": "{ size: string; chvein: BenchRow; otel: BenchRow; cpu: string; memory: string }",
             "OTLP": "BenchRow[]", "NDJSON": "BenchRow[]",
             "WORKERS": "{ mode: string; workers: number; rowsPerSec: number; cpuSec: number; peakRssMib: number }[]"}
    head = """// Generated from bench/*.csv by bench/render.py. Do not edit.
export interface BenchRow {
  workload: string; size: string; name: string; kind: string; logs: number; medianMs: number; minMs: number; maxMs: number;
  rowsPerSec: number; cpuSec: number; peakRssMib: number; binMib: number; verified: number; sustained: number | null; allRows: boolean;
}
"""
    body = ""
    for k, v in data.items():
        text = json.dumps(v, ensure_ascii=False)
        if isinstance(v, list):
            text = "[\n" + "".join(f"  {json.dumps(x, ensure_ascii=False)},\n" for x in v) + "]"
        body += f"\nexport const {k}: {types[k]} = {text};\n"
    return head + body


# --- Chart ------------------------------------------------------------------

LABEL = {"chvein": "chvein", "otel": "OTel Collector", "vector": "Vector", "go": "simple Go shipper", "rust": "simple Rust shipper"}


def svg(d):
    """Four small bar charts: CPU and memory, for each workload. One accent color marks chvein."""
    size = "1M"
    otlp = [pick(d["otlp"], size, "chvein", no=("no-redact",)), pick(d["otlp"], size, "otel")]
    # chvein's default for serve is RowBinary+LZ4; JSON+Gzip is what the Go, Rust and Vector rows send.
    nd = [pick(d["ndjson"], size, "chvein", "RowBinary+LZ4"), pick(d["ndjson"], size, "chvein", "JSON+Gzip", no=("generic",)),
          pick(d["ndjson"], size, "otel"), pick(d["ndjson"], size, "vector"),
          next((r for r in d["ndjson"] if r["size"] == size and r["kind"] == "go"), None),
          next((r for r in d["ndjson"] if r["size"] == size and r["kind"] == "rust"), None)]
    nd = [r for r in nd if r]
    names = {id(nd[0]): "chvein, RowBinary", id(nd[1]): "chvein, JSON"}
    o, y = [], 84
    for title, rows in ((f"{size} OpenTelemetry logs over OTLP/HTTP (chvein redacts, the Collector does not)", otlp),
                        (f"{size} NDJSON logs from a file, filtered and redacted", nd)):
        o.append(f'<text x="28" y="{y}" class="h">{title}</text>')
        y += 26
        for col, (metric, key, fmt) in enumerate((("CPU time, seconds", "cpuSec", "{:.2f}"), ("Peak memory, MiB", "peakRssMib", "{:,.0f}"))):
            x = 28 + 420 * col
            o.append(f'<text x="{x}" y="{y}" class="m">{metric} (lower is better)</text>')
            top = max(r[key] for r in rows)
            for i, r in enumerate(rows):
                by, width = y + 14 + i * 24, max(3, round(210 * r[key] / top, 1))
                mine = r["kind"] == "chvein"
                name = names.get(id(r), LABEL[r["kind"]]) + ("†" if r["allRows"] else "")
                o.append(f'<text x="{x}" y="{by + 11}" class="{"c" if mine else "l"}">{name}</text>')
                o.append(f'<path d="M{x + 132} {by}h{width - 3:g}a3 3 0 0 1 3 3v8a3 3 0 0 1 -3 3h-{width - 3:g}z" fill="{"#faff69" if mine else "#6e7681"}"/>')
                o.append(f'<text x="{x + 138 + width:g}" y="{by + 11}" class="{"c" if mine else "l"}">{fmt.format(r[key])}</text>')
        y += 14 + len(rows) * 24 + 32
    if any(r["allRows"] for r in nd):
        o.append(f'<text x="28" y="{y - 12}" class="m">† Inserted every row without filtering or redacting in this run.</text>')
        y += 14
    words, line = provenance(d).split(), ""
    for w in words + [None]:
        if w is None or len(line) + len(w) > 130:
            o.append(f'<text x="28" y="{y - 8}" class="m">{html.escape(line.strip())}</text>')
            y, line = y + 17, ""
        line += f" {w}"
    h = y + 4
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 {h}" width="880" height="{h}" role="img" aria-label="CPU time and peak memory for one million logs" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, Helvetica, Arial, sans-serif">
<style>text{{font-size:12px;fill:#adbac7}}.t{{font-size:18px;font-weight:700;fill:#f0f6fc}}.h{{font-size:13.5px;font-weight:600;fill:#f0f6fc}}.m{{font-size:11.5px;fill:#8b949e}}.c{{fill:#f0f6fc;font-weight:600}}</style>
<rect x="0.5" y="0.5" width="879" height="{h - 1}" rx="12" fill="#0d1117" stroke="#30363d"/>
<text x="28" y="40" class="t">chvein: CPU and memory to put 1M logs into ClickHouse</text>
{chr(10).join(o)}
</svg>
"""


# --- Files ------------------------------------------------------------------

def block(path, name, text):
    """Replace what is between <!-- bench:NAME --> and <!-- /bench:NAME -->."""
    with open(os.path.join(ROOT, path)) as f:
        old = f.read()
    new, n = re.subn(rf"(<!-- bench:{name} -->\n).*?([ ]*<!-- /bench:{name} -->)", lambda m: m[1] + text + "\n" + m[2], old, flags=re.S)
    if n != 1:
        sys.exit(f"{path}: expected one bench:{name} block, found {n}")
    return new


def main():
    d = load(BENCH)
    outputs = {
        "docs/benchmarks.svg": svg(d),
        "site/src/data/benchmarks.generated.ts": site_data(d),
        "README.md": block("README.md", "readme", readme(d)),
        "docs/benchmarks.md": block("docs/benchmarks.md", "results", results(d)),
        "site/index.html": block("site/index.html", "meta", meta(d)),
    }
    stale = []
    for rel, text in outputs.items():
        path = os.path.join(ROOT, rel)
        old = open(path).read() if os.path.exists(path) else None
        if old == text:
            continue
        stale.append(rel)
        if "--check" not in sys.argv:
            with open(path, "w") as f:
                f.write(text)
    if stale and "--check" in sys.argv:
        sys.exit("These do not match bench/*.csv; run python3 bench/render.py:\n  " + "\n  ".join(stale))
    print("up to date" if not stale else "updated " + ", ".join(stale))


if __name__ == "__main__":
    main()
