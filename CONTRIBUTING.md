# Contributing to `chvein`

## Toolchain

`chvein` is built with **Blood `0.0.28`** (pinned in CI). Install the exact version:

```bash
curl -fsSL https://blood-lang.org/install.sh | sh -s -- --version 0.0.28
export PATH="$HOME/.blood/bin:$PATH"
```

## Local Verification

Run before opening a PR:

```bash
# 1. Typecheck, unit/fuzz tests, and lint (must be 0 findings)
blood check && blood test && blood lint

# 2. Build portable release binaries & verify binary size budget (+10% guard)
BLOOD_CPU=generic blood build chvein.main --release --lto=full -o bin/chvein-generic && strip -s bin/chvein-generic
BLOOD_CPU=generic blood build chvein.main --release --opt=s --lto=full -o bin/chvein-small && strip -s bin/chvein-small
./scripts/check-size-budget.sh ./bin

# 3. Live ClickHouse smoke & E2E tests (point CHVEIN_TEST_CH_URL at a local ClickHouse HTTP endpoint)
CHVEIN_BIN=./bin/chvein-generic CHVEIN_TEST_CH_URL=http://127.0.0.1:8123 ./scripts/smoke.sh
CHVEIN_BIN=./bin/chvein-generic CHVEIN_TEST_CH_URL=http://127.0.0.1:8123 python3 bench/e2e_live_clickhouse.py
```

For website changes under `site/`:

```bash
cd site && npm ci && npm run build
```

## CI / CD Workflows

| Workflow | Trigger | What it runs |
|---|---|---|
| `.github/workflows/ci.yml` | Push & PR to `main` | Pinned Blood `0.0.28` `check` / `test` / `lint`, `BLOOD_CPU=generic` release builds, +10% binary size budget guard, live ClickHouse `26.11` service-container smoke + 8/8 E2E suite, and `site/` TypeScript + Vite build |
| `.github/workflows/pages.yml` | Push to `main` (`site/**`, `bench/RESULTS.md`, `bench/*.csv`) & manual dispatch | Builds `site/` and deploys to GitHub Pages via `actions/deploy-pages` |
| `.github/workflows/release.yml` | Git tag `v*` | Runs full checks, builds `chvein-linux-x86_64`, `chvein-small-linux-x86_64`, and `SHA256SUMS`, publishes a GitHub Release, and pushes the versioned image to GHCR |

### Updating the Binary Size Baseline

If an intentional feature increases binary size past the +10% guard in `scripts/size-baseline.json`, explain the growth in your PR and update `scripts/size-baseline.json` in the same change.
