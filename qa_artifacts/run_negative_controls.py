"""Negative controls: partial or over broad fixes must fail.

Each control starts from the reference solution and breaks exactly
one of the four fixes, or redacts so aggressively that query terms
are destroyed. Every control is expected to fail the suite, which
shows the tests neither wave partial work through nor punish a
correct fix for the wrong reason.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_lib import ROOT, cleanup, make_workspace, run_tests, write_output

CONTROLS = [
    ("NC-1", "log_redaction.py", "only logging left unrepaired"),
    ("NC-2", "recall.py", "only recall left unrepaired"),
    ("NC-3", "cursor_codec.py", "only cursor left unrepaired"),
    ("NC-4", "retention.py", "only retention left unrepaired"),
]


def run_negative_controls() -> list:
    template = make_workspace("reference.patch")
    rows = []
    try:
        for control_id, module, description in CONTROLS:
            workspace = make_workspace()
            try:
                shutil.rmtree(workspace)
                shutil.copytree(template, workspace)
                baseline = (ROOT / "environment" / "app" / module)
                shutil.copyfile(
                    baseline, workspace / "environment" / "app" / module)
                outcome = run_tests(workspace)
                rows.append((control_id, description, outcome))
            finally:
                cleanup(workspace)
        workspace = make_workspace()
        try:
            shutil.rmtree(workspace)
            shutil.copytree(template, workspace)
            target = workspace / "environment" / "app" / "log_redaction.py"
            text = target.read_text(encoding="utf-8")
            target.write_text(text.replace("return masked", "return '***'", 1),
                              encoding="utf-8")
            outcome = run_tests(workspace)
            rows.append(("NC-5", "over broad redaction destroys terms",
                         outcome))
        finally:
            cleanup(workspace)
    finally:
        cleanup(template)
    lines = []
    for control_id, description, outcome in rows:
        lines.append("%s %s exit_code=%d failures=%d expected=fail"
                     % (control_id, description, outcome["exit_code"],
                        len(outcome["failures"])))
    write_output("negative_controls.txt", "\n".join(lines) + "\n")
    return rows


if __name__ == "__main__":
    controls = run_negative_controls()
    ok = all(outcome["exit_code"] != 0 for _id, _desc, outcome in controls)
    print("negative_controls=%d all_failed_as_expected=%s"
          % (len(controls), ok))
    raise SystemExit(0 if ok else 1)
