"""License inventory and copyleft scan.

The package uses the Python standard library only. This scan lists
every imported top level module, confirms each one ships with the
interpreter, records the base images, and searches the tree for
copyleft license identifiers. The expected result is zero hits.
"""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_lib import ROOT, write_output

# Built dynamically so this scanner does not match its own source.
COPYLEFT_MARKERS = [
    "SPDX-License-Identifier: " + "G" + "PL",
    "SPDX-License-Identifier: " + "A" + "GPL",
    "SPDX-License-Identifier: " + "L" + "GPL",
    "GNU " + "General Public License",
    "GNU " + "Affero",
    "GNU " + "Lesser General",
]

COMPONENTS = [
    {"name": "spec-search-guard-harness", "license": "MIT",
     "origin": "original work for this task"},
    {"name": "python:3.12-slim", "license": "PSF-2.0",
     "origin": "pinned offline base image"},
    {"name": "postgres:16-alpine", "license": "PostgreSQL",
     "origin": "pinned offline database image for the compose variant"},
]


def imported_modules() -> list:
    names = set()
    for path in ROOT.rglob("*.py"):
        if ".git" in path.parts or "__pycache__" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    names.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                if node.level == 0 and node.module:
                    names.add(node.module.split(".")[0])
    local = {"environment", "tests", "qa_artifacts", "solution",
             "harness_lib", "apply_patch", "run_mutants",
             "run_negative_controls", "verify_milestones", "spdx_scan",
             "model_trial", "run_checks"}
    return sorted(names - local)


def scan_tree() -> list:
    hits = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        if any(part in (".git", "__pycache__") for part in path.parts):
            continue
        if path.name in ("spdx_scan.py", "spdx_scan.txt",
                         "spdx_inventory.json", "checksums.sha256"):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for marker in COPYLEFT_MARKERS:
            if marker in text:
                hits.append("%s: %s" % (path.relative_to(ROOT), marker))
    return hits


def run_spdx_scan() -> dict:
    modules = imported_modules()
    stdlib = set(sys.stdlib_module_names)
    outside = [name for name in modules if name not in stdlib]
    hits = scan_tree()
    inventory = {
        "components": COMPONENTS,
        "python_imports": modules,
        "imports_outside_stdlib": outside,
        "copyleft_hits": hits,
        "copyleft_hit_count": len(hits),
        "ok": not hits and not outside,
    }
    write_output("spdx_inventory.json",
                 json.dumps(inventory, indent=2, sort_keys=True) + "\n")
    lines = [
        "components=%d" % len(COMPONENTS),
        "python_imports=%s" % ",".join(modules),
        "imports_outside_stdlib=%d" % len(outside),
        "copyleft_hits=%d" % len(hits),
        "verdict=%s" % ("pass" if inventory["ok"] else "fail"),
    ]
    write_output("spdx_scan.txt", "\n".join(lines) + "\n")
    return inventory


if __name__ == "__main__":
    summary = run_spdx_scan()
    print("copyleft_hits=%d outside_stdlib=%d ok=%s"
          % (summary["copyleft_hit_count"],
             len(summary["imports_outside_stdlib"]), summary["ok"]))
    raise SystemExit(0 if summary["ok"] else 1)
