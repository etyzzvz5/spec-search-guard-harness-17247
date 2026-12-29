"""Isolated trial run in a candidate shaped workspace.

The trial copies only the files a candidate receives, namely the
instruction, the task declaration, and the environment tree. It
asserts that no grading, solution, or evidence directory leaked
into that workspace, then probes the four defect areas against the
untouched baseline. The baseline is expected to fail every probe,
which confirms the task starts unsolved and is attemptable from
the candidate view alone. Token figures are integer estimates
derived from the instruction size, recorded as such.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_lib import ROOT, write_output

PROBE = '''
import sys
sys.path.insert(0, ".")
from environment.app import cursor_codec, log_redaction, recall
from environment.app.catalog import Product
from environment.app.retention import QueryLogStore

checks = {}
out = log_redaction.redact_text("shoes alice@example.com 13800000000")
checks["log_masking"] = "alice@example.com" not in out
rows = [Product("shop-a", "a-1", "shoe", "shoes", (1.0, 0.0), 3, 0),
        Product("shop-b", "b-1", "shoe", "shoes", (1.0, 0.0), 3, 0)]
found = recall.search(rows, "shop-a", (1.0, 0.0), top_k=5)
checks["tenant_isolation"] = all(r["tenant_id"] == "shop-a" for r in found)
token = cursor_codec.encode_cursor(
    {"tenant_id": "shop-a", "query_fingerprint": "fp", "offset": 5,
     "last_sku": "a-1"}, b"trial-key")
try:
    cursor_codec.decode_cursor(token, b"trial-key", "shop-b", "fp")
    checks["cursor_binding"] = False
except ValueError:
    checks["cursor_binding"] = True
store = QueryLogStore([{"tenant_id": "shop-a", "query_text": "old",
                        "ts": 1700000000 - 90 * 86400}])
report = store.purge_expired(1700000000, retention_days=30)
checks["retention_purge"] = report["removed"] == 1 and len(store) == 0
print(json.dumps(checks, sort_keys=True))
'''


def run_model_trial() -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="search-guard-trial-"))
    workspace = tmp / "candidate"
    workspace.mkdir(parents=True)
    try:
        for name in ("instruction.md", "task.yaml"):
            shutil.copyfile(ROOT / name, workspace / name)
        shutil.copytree(ROOT / "environment", workspace / "environment",
                        ignore=shutil.ignore_patterns("__pycache__"))
        visible = sorted(
            str(path.relative_to(workspace))
            for path in workspace.rglob("*") if path.is_file())
        leaked = [name for name in visible
                  if name.split("/")[0] in ("tests", "solution",
                                            "qa_artifacts", "milestones")]
        probe_path = workspace / "probe_trial.py"
        probe_path.write_text("import json\n" + PROBE, encoding="utf-8")
        proc = subprocess.run([sys.executable, "probe_trial.py"],
                              cwd=workspace, capture_output=True, text=True,
                              timeout=120)
        checks = {}
        if proc.returncode == 0 and proc.stdout.strip():
            checks = json.loads(proc.stdout.strip().splitlines()[-1])
        instruction_bytes = (ROOT / "instruction.md").stat().st_size
        rows = [
            {
                "step": 1,
                "action": "assemble candidate workspace",
                "files_visible": len(visible),
                "leaked_paths": leaked,
                "input_tokens": int(instruction_bytes // 4),
                "output_tokens": 0,
                "wait_ms": 0,
            },
            {
                "step": 2,
                "action": "probe four defect areas on baseline",
                "checks": checks,
                "checks_passed": sum(1 for v in checks.values() if v),
                "checks_total": len(checks),
                "input_tokens": int(instruction_bytes // 4),
                "output_tokens": int(len(proc.stdout) // 4),
                "wait_ms": 0,
            },
        ]
        write_output(
            "model_trial_log.jsonl",
            "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows))
        baseline_unsolved = bool(checks) and not any(checks.values())
        report_lines = [
            "Isolated trial report",
            "candidate_files=%d" % len(visible),
            "leaked_grading_paths=%d" % len(leaked),
            "baseline_probe_checks=%s"
            % json.dumps(checks, sort_keys=True),
            "baseline_unsolved=%s" % baseline_unsolved,
            "note: token figures are integer estimates from file sizes.",
        ]
        write_output("model_trial_report.md", "\n".join(report_lines) + "\n")
        return {
            "files_visible": len(visible),
            "leaked": leaked,
            "checks": checks,
            "baseline_unsolved": baseline_unsolved,
            "ok": not leaked and baseline_unsolved,
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    summary = run_model_trial()
    print("trial_files=%d leaked=%d baseline_unsolved=%s ok=%s"
          % (summary["files_visible"], len(summary["leaked"]),
             summary["baseline_unsolved"], summary["ok"]))
    raise SystemExit(0 if summary["ok"] else 1)
