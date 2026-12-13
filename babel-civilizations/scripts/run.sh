#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
BIN="${BABEL_BIN:-target/release/babel}"
if [[ ! -x "$BIN" ]]; then
  cargo build --release --locked
fi
exec "$BIN" serve --host "${BABEL_HOST:-0.0.0.0}" --port "${BABEL_PORT:-8787}" --data-dir "${BABEL_DATA_DIR:-data}"
