#!/usr/bin/env bash
# Every test that needs a running ClickHouse, plus a 10k-row benchmark run. Reports all failures, not just the first.
#   pip install -r test/live/requirements.txt
#   CHVEIN_BIN=bin/chvein-generic CHVEIN_TEST_CH_URL=http://127.0.0.1:8123 scripts/live-tests.sh
# Each test creates and drops its own database.
set -uo pipefail
cd "$(dirname "$0")/.." || exit
CHVEIN_BIN="$(realpath "${CHVEIN_BIN:-bin/chvein-generic}")"
export CHVEIN_BIN CHVEIN_TEST_CH_URL="${CHVEIN_TEST_CH_URL:-http://127.0.0.1:8123}"

failed=()
check() {
  echo "=== $*"
  "$@" || failed+=("$*")
}

check scripts/smoke.sh
check python3 bench/e2e_live_clickhouse.py
for t in test/live/test_*.py; do
  check python3 "$t"
done
check python3 bench/run.py --smoke --url "${CHVEIN_TEST_CH_URL}"

if [ ${#failed[@]} -gt 0 ]; then
  printf 'FAILED: %s\n' "${failed[@]}"
  exit 1
fi
echo "All live tests passed"
