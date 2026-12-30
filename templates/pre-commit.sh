#!/usr/bin/env bash
set -e

# >>> stop-manual-testing fail-closed gate >>>
SMT_RUNNER=".smt/smt.py"
if [ ! -f "$SMT_RUNNER" ]; then
  SMT_RUNNER="scripts/smt.py"
fi
if [ -f ".smt/contract.json" ]; then
  python3 "$SMT_RUNNER" --project . check || exit 1
fi
# <<< stop-manual-testing fail-closed gate <<<
