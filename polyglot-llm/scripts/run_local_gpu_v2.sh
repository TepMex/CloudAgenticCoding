#!/usr/bin/env bash
# Target GPU protocol for Polyglot v2. Does not invent measurements.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT/backend${PYTHONPATH:+:$PYTHONPATH}"
python3 -m polyglot doctor
python3 -m polyglot analyze-tokenizer
python3 -m polyglot prepare-datasets --protocol v2
python3 -m polyglot run E11 --protocol v2 --suite research
python3 -m polyglot run E09 --protocol v2 --suite research
python3 -m polyglot run-all --protocol v2 --suite screening --budget-hours 8
python3 -m polyglot compare --protocols v1,v2
python3 -m polyglot report --protocol v2
echo "Open the UI with: python3 -m polyglot serve"
