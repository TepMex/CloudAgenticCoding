#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if ! command -v cargo >/dev/null 2>&1; then
  echo "Rust toolchain is required to build Babel."
  exit 1
fi
cargo build --release --locked
mkdir -p data
echo "Built target/release/babel"
