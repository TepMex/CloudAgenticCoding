#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT/backend${PYTHONPATH:+:$PYTHONPATH}"
python3 -m polyglot audit
python3 -m polyglot prepare-datasets --protocol v2
python3 -m polyglot run E11 --protocol v2 --suite "${SUITE:-pilot}"
python3 -m polyglot run E09 --protocol v2 --suite "${SUITE:-pilot}"
python3 -m polyglot run-all --protocol v2 --suite "${SUITE:-pilot}" --budget-hours "${BUDGET_HOURS:-8}"
python3 -m polyglot compare --protocols v1,v2
python3 -m polyglot report --protocol v2
