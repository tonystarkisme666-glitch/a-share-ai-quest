#!/usr/bin/env bash
set -euo pipefail

ACTION="${1:-probe}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PYTHONUTF8=1

cd "$ROOT_DIR"
case "$ACTION" in
  probe)
    python3 engine/probe_quotes.py
    ;;
  test)
    python3 -m unittest discover -s tests -v
    ;;
  init|auto|midday|close|patrol)
    shift || true
    python3 engine/run_trading_cycle.py --mode "$ACTION" "$@"
    ;;
  *)
    echo "Usage: $0 {probe|test|init|auto|midday|close|patrol} [extra args]"
    exit 1
    ;;
esac
