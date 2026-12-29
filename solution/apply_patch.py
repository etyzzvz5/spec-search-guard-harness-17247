"""Pure Python unified diff applier.

The verification container is a clean python:3.12-slim image with no
network. It has no version control binary and no diff utility, so
patches are applied here with the standard library only.

Usage: python3 solution/apply_patch.py PATCH_FILE TARGET_ROOT
Paths inside the patch are of the form a/environment/app/x.py and
b/environment/app/x.py, applied relative to TARGET_ROOT.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def parse_patch(text: str):
    """Yield (relative_path, hunks) for each file in the patch."""
    files = []
    current = None
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith("+++ "):
            target = line[4:].strip()
            if target.startswith("b/"):
                target = target[2:]
            current = (target, [])
            files.append(current)
            index += 1
            continue
        match = HUNK_RE.match(line)
        if match and current is not None:
            old_start = int(match.group(1))
            hunk = {"old_start": old_start, "lines": []}
            current[1].append(hunk)
            index += 1
            while index < len(lines):
                body = lines[index]
                if body.startswith(("--- ", "+++ ", "@@ ")):
                    break
                if body.startswith("\\"):
                    index += 1
                    continue
                if body[:1] in (" ", "+", "-") or body == "":
                    hunk["lines"].append(body)
                    index += 1
                    continue
                break
            continue
        index += 1
    return files


def apply_hunks(original: list, hunks) -> list:
    result = list(original)
    shift = 0
    for hunk in hunks:
        position = hunk["old_start"] - 1 + shift
        if hunk["old_start"] == 0:
            position = 0 + shift
        cursor = position
        for body in hunk["lines"]:
            tag, content = (body[:1] or " "), body[1:]
            if tag == " ":
                if cursor >= len(result) or result[cursor] != content:
                    raise ValueError("context mismatch at line %d" % cursor)
                cursor += 1
            elif tag == "-":
                if cursor >= len(result) or result[cursor] != content:
                    raise ValueError("removal mismatch at line %d" % cursor)
                del result[cursor]
                shift -= 1
            elif tag == "+":
                result.insert(cursor, content)
                cursor += 1
                shift += 1
    return result


def apply_patch(patch_path: Path, target_root: Path) -> list:
    text = patch_path.read_text(encoding="utf-8")
    changed = []
    for relative, hunks in parse_patch(text):
        destination = target_root / relative
        original = []
        if destination.is_file():
            original = destination.read_text(encoding="utf-8").splitlines()
        updated = apply_hunks(original, hunks)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text("\n".join(updated) + "\n", encoding="utf-8")
        changed.append(relative)
    return changed


def main(argv) -> int:
    if len(argv) != 3:
        print("usage: apply_patch.py PATCH_FILE TARGET_ROOT")
        return 2
    changed = apply_patch(Path(argv[1]), Path(argv[2]))
    for relative in changed:
        print("patched %s" % relative)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
