#!/usr/bin/env bash
# Run from any directory with Python 3 and Node on PATH.
set -eu
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
python3 audit/finance.py
cd model
node site/verify_model.js
python3 verify_launch.py
python3 verify_waiting.py
python3 verify_spending.py "$work/spending.csv"
python3 multipliers.py "$work/multipliers"
node site/verify_multipliers.js "$work/multipliers"
