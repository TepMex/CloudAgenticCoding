#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Rebuild the binary and keep the existing data directory.
cargo build --release --locked
echo "Updated binary. Experiment data in ${BABEL_DATA_DIR:-data} was left in place."
