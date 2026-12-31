# Contributing

Bug reports, log formats chvein reads badly, and benchmark results from other machines are as welcome as code.

## Build and test

You need Linux, or Docker on other systems. chvein is written in Blood 0.0.28; newer versions may not compile it.

```bash
sudo apt-get install -y binutils clang curl git lld
./scripts/install-blood.sh && export PATH="$HOME/.blood/bin:$PATH"

blood check && blood lint && blood test   # no ClickHouse needed
./scripts/build-release.sh                # bin/chvein-generic and bin/chvein-small
```

On macOS, `blood check` works, but linking does not. Build with `docker build -t chvein .`.

The live tests need a ClickHouse. Each one creates and drops its own database:

```bash
docker run -d --name clickhouse -p 127.0.0.1:8123:8123 -p 127.0.0.1:9000:9000 -e CLICKHOUSE_SKIP_USER_SETUP=1 clickhouse/clickhouse-server:26.11
pip install -r test/live/requirements.txt
./scripts/live-tests.sh
```

## Documentation and website

The pages under `docs/` are the documentation, on GitHub and on the website.

- `test/live/test_docs.py` compares settings, defaults, flags, metrics and masking examples in the docs with the binary. Change both together.
- Benchmark numbers come from `bench/*.csv`. Do not type them by hand: run `python3 bench/render.py`.
- `./scripts/set-version.sh vX.Y.Z` points all download links at a release.

```bash
cd site && npm ci && npm run dev
```

## What CI checks

| Workflow | When | What |
|---|---|---|
| `ci.yml` | Push to `main`, pull requests | Unit tests, build and live tests on x86_64 and arm64; container image and demo; manifests, scripts, generated files; website |
| `release.yml` | Tag `v*` | All of the above on the tagged commit, then publishes the image and the binaries |
| `bench.yml` | By hand | The full benchmark on a public runner; results are uploaded, not committed |
| `pages.yml` | Changes to `site/` or `docs/` on `main` | Publishes the website |

The build fails if a binary grows more than 10% over `scripts/size-baseline.json`. If the growth is worth it, say why in the pull request and update the file.

## Releasing

1. Set the version in `pkg/model/version.blood` and run `scripts/set-version.sh`.
2. Date the entry in `CHANGELOG.md` and write `docs/release-notes/<tag>.md`.
3. Push the tag. Nothing is published unless every check passes.
