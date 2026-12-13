#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
rm -rf target
if [[ "${1:-}" == "--purge-data" ]]; then
  rm -rf data
  echo "Removed build artifacts and experiment data."
else
  echo "Removed build artifacts. Experiment data was kept. Pass --purge-data to delete it."
fi
