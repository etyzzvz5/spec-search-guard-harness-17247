"""Shared helpers for the qa_artifacts verification scripts.

Everything here uses the Python standard library only, works with
no network, and writes only to temporary directories plus the
qa_artifacts output files. Test output is normalised so repeated
runs produce byte identical evidence files.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QA_DIR = ROOT / "qa_artifacts"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "solution"))

from apply_patch import apply_patch  # noqa: E402

IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".git")
TIME_RE = re.compile(r"in \d+\.\d+s")
FAIL_RE = re.compile(r"^(?:FAIL|ERROR): (\S+)", re.M)
RAN_RE = re.compile(r"Ran (\d+) tests")


def make_workspace(patch_name=None) -> Path:
    """Copy the repo to a temp dir, optionally applying a solution."""
    tmp = Path(tempfile.mkdtemp(prefix="search-guard-"))
    workspace = tmp / "repo"
    shutil.copytree(ROOT, workspace, ignore=IGNORE)
    if patch_name:
        apply_patch(workspace / "solution" / patch_name, workspace)
    return workspace


def cleanup(workspace: Path) -> None:
    shutil.rmtree(workspace.parent, ignore_errors=True)


def run_tests(workspace: Path, pattern=None):
    command = [sys.executable, "-m", "unittest", "discover", "-s", "tests"]
    if pattern:
        command = [sys.executable, "-m", "unittest", pattern]
    proc = subprocess.run(command, cwd=workspace, capture_output=True,
                          text=True, timeout=300)
    output = TIME_RE.sub("in <elapsed>", proc.stderr + proc.stdout)
    output = output.replace(str(workspace), "<workspace>")
    ran = RAN_RE.search(output)
    return {
        "exit_code": proc.returncode,
        "tests_run": int(ran.group(1)) if ran else 0,
        "failures": sorted(set(FAIL_RE.findall(output))),
        "output": output.strip(),
    }


def write_output(name: str, text: str) -> None:
    try:
        QA_DIR.mkdir(parents=True, exist_ok=True)
        (QA_DIR / name).write_text(text, encoding="utf-8")
    except OSError:
        fallback = Path(tempfile.gettempdir()) / "search-guard-qa"
        fallback.mkdir(parents=True, exist_ok=True)
        (fallback / name).write_text(text, encoding="utf-8")


def result_text(label: str, result: dict) -> str:
    lines = [
        "label=%s" % label,
        "exit_code=%d" % result["exit_code"],
        "tests_run=%d" % result["tests_run"],
        "failures=%d" % len(result["failures"]),
    ]
    for name in result["failures"]:
        lines.append("failed=%s" % name)
    lines.append("verdict=%s" % ("pass" if result["exit_code"] == 0
                                 else "fail"))
    return "\n".join(lines) + "\n"
