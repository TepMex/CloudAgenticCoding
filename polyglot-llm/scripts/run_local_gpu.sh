#!/usr/bin/env bash
# Full local protocol for the target GPU. Does not invent results.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT/backend${PYTHONPATH:+:$PYTHONPATH}"
python3 -m polyglot doctor
python3 -m polyglot analyze-tokenizer
python3 -m polyglot prepare-datasets
python3 -m polyglot run-all --suite pilot
python3 -m polyglot run-all --suite screening --experiments E00,E02,E08,E09,E11,E12,E13,E18
python3 -m polyglot report
echo "Open the UI with: python3 -m polyglot serve"
