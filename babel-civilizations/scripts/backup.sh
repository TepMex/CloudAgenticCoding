#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
SRC="${BABEL_DATA_DIR:-data}"
DEST="${1:-backup-$(date +%Y%m%d-%H%M%S).tar}"
tar -cf "$DEST" "$SRC"
echo "Wrote $DEST"
