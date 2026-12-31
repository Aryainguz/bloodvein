# Contributing to `vein`

## Toolchain

`vein` is built with **Blood `0.0.28`** (pinned in CI). Install the exact version:

```bash
curl -fsSL https://blood-lang.org/install.sh | sh -s -- --version 0.0.28
export PATH="$HOME/.blood/bin:$PATH"
```

## Local Verification

Run before opening a PR:

```bash
# 1. Typecheck, 32 unit/fuzz tests, and lint (must be 0 findings)
blood check && blood test && blood lint

# 2. Build portable release binaries & verify binary size budget (+10% guard)
BLOOD_CPU=generic blood build vein.main --release --lto=full -o bin/vein-generic && strip -s bin/vein-generic
BLOOD_CPU=generic blood build vein.main --release --opt=s --lto=full -o bin/vein-small && strip -s bin/vein-small
./scripts/check-size-budget.sh ./bin

# 3. Live ClickHouse smoke & E2E tests (point VEIN_TEST_CH_URL at a local ClickHouse HTTP endpoint)
VEIN_BIN=./bin/vein-generic VEIN_TEST_CH_URL=http://127.0.0.1:8123 ./scripts/smoke.sh
VEIN_BIN=./bin/vein-generic VEIN_TEST_CH_URL=http://127.0.0.1:8123 python3 bench/e2e_live_clickhouse.py
```

For website changes under `site/`:

```bash
cd site && npm ci && npm run build
```

## CI / CD Workflows

| Workflow | Trigger | What it runs |
|---|---|---|
| `.github/workflows/ci.yml` | Push & PR to `main` | Pinned Blood `0.0.28` `check` / `test` / `lint`, `BLOOD_CPU=generic` release builds, +10% binary size budget guard, live ClickHouse `26.11` service-container smoke + 6/6 E2E suite, and `site/` TypeScript + Vite build |
| `.github/workflows/pages.yml` | Push to `main` (`site/**`, `bench/RESULTS.md`, `bench/*.csv`) & manual dispatch | Builds `site/` and deploys to GitHub Pages via `actions/deploy-pages` |
| `.github/workflows/release.yml` | Git tag `v*` | Runs full checks, builds `vein-native-generic-x86_64-linux`, `vein-small-x86_64-linux`, and `SHA256SUMS`, and creates a draft GitHub Release |

### Updating the Binary Size Baseline

If an intentional feature increases binary size past the +10% guard in `scripts/size-baseline.json`, explain the growth in your PR and update `scripts/size-baseline.json` in the same change.
