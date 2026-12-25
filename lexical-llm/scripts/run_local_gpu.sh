#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
export PYTHONPATH=.
python -m src.cli doctor
python -m src.cli prepare
python -m src.cli analyze-tokenizer
python -m src.cli run --phase smoke
python -m src.cli run --phase development
python -m src.cli run --phase optimization
python -m src.cli run --phase final
python -m src.cli run --phase literary
python -m src.cli evaluate
python -m src.cli report
