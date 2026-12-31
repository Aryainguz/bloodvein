# Contributing to `vein`

Thanks for your interest in contributing to `vein`.

## Development Prerequisites

- Blood toolchain `0.0.28+` (`blood --version`)
- Python 3.11+ (for benchmark & E2E scripts)
- Local ClickHouse server (optional, required for `bench/e2e_live_clickhouse.py`)

## Quality Gate

Before opening a pull request, ensure all checks pass with zero warnings:

```bash
blood check
blood test
blood lint
```

If you modify sink, wire encoding, checkpointing, or CLI behavior, also run the live ClickHouse E2E suite:

```bash
python3 bench/e2e_live_clickhouse.py
```

## Commit Style

Use [Conventional Commits](https://www.conventionalcommits.org/) (`feat(sink): ...`, `fix(tail): ...`, `bench: ...`, `docs: ...`). Keep each commit focused on one logical change.
