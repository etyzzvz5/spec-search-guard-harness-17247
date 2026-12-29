#!/bin/sh
# One command verification for this package.
# Runs offline with the Python 3.12 standard library only.
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
exec python3 qa_artifacts/run_checks.py "$@"
