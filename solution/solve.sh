#!/bin/sh
# Apply the reference solution to the workspace in place.
# Uses the pure Python applier, so it works in a bare slim image.
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
python3 "$ROOT/solution/apply_patch.py" "$ROOT/solution/reference.patch" "$ROOT"
