"""Single entry point for every acceptance check in this package.

Usage:
  python3 qa_artifacts/run_checks.py            full run, exit 0 on pass
  python3 qa_artifacts/run_checks.py ac1        one acceptance clause
  python3 qa_artifacts/run_checks.py mutation   one named section

Sections: ac1 layout and reproducibility, ac2 baseline fails while
reference and alternative pass, ac3 mutation and negative controls,
ac4 milestones, ac5 isolated trial and integrity, ac6 license scan
and checksum manifest. Aliases: alt, mutation, milestones, trial,
license. Standard library only, no network, deterministic output.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from harness_lib import (QA_DIR, ROOT, cleanup, make_workspace, run_tests,
                         result_text, write_output)
from model_trial import run_model_trial
from run_mutants import run_mutants
from run_negative_controls import run_negative_controls
from spdx_scan import run_spdx_scan
from verify_milestones import verify_milestones

REQUIRED_PATHS = [
    "instruction.md", "task.yaml", "Dockerfile", "docker-compose.yml",
    "README.md", "LICENSE", "docs/LICENSE_PROVENANCE.md", "docs/ARCHITECTURE.md",
    "environment/app/catalog.py", "environment/app/gateway.py",
    "environment/app/log_redaction.py", "environment/app/recall.py",
    "environment/app/cursor_codec.py", "environment/app/retention.py",
    "environment/seed_search_data.py", "environment/db/schema.sql",
    "solution/reference.patch", "solution/alt_impl.patch",
    "solution/solve.sh", "solution/apply_patch.py",
    "tests/test_outputs.py", "tests/test_integrity.py",
    "milestones/DAG.json", "milestones/trace.jsonl",
    "qa_artifacts/verify_all.sh", "qa_artifacts/REPRODUCE.md",
]


def check_layout_and_repro() -> bool:
    missing = [name for name in REQUIRED_PATHS if not (ROOT / name).is_file()]
    from environment.seed_search_data import seed_digest
    first = seed_digest()
    second = seed_digest()
    lines = [
        "required_files=%d" % len(REQUIRED_PATHS),
        "missing_files=%s" % (",".join(missing) if missing else "none"),
        "seed_digest_run1=%s" % first,
        "seed_digest_run2=%s" % second,
        "reproducible=%s" % (first == second),
    ]
    write_output("repro_digest.txt", "\n".join(lines) + "\n")
    ok = not missing and first == second
    print("ac1 layout missing=%d reproducible=%s" % (len(missing),
                                                     first == second))
    return ok


def check_baseline_and_solutions() -> bool:
    outcomes = {}
    for label, patch_name, expect_pass in (
            ("nop", None, False),
            ("oracle", "reference.patch", True),
            ("alt_impl", "alt_impl.patch", True)):
        workspace = make_workspace(patch_name)
        try:
            result = run_tests(workspace)
        finally:
            cleanup(workspace)
        outcomes[label] = (result, expect_pass)
        write_output("%s_result.txt" % label, result_text(label, result))
        print("ac2 %s exit_code=%d tests=%d failures=%d"
              % (label, result["exit_code"], result["tests_run"],
                 len(result["failures"])))
    return all((result["exit_code"] == 0) == expect
               for result, expect in outcomes.values())


def check_mutation() -> bool:
    report = run_mutants()
    controls = run_negative_controls()
    controls_ok = all(outcome["exit_code"] != 0
                      for _id, _desc, outcome in controls)
    print("ac3 mutants=%d detected=%d detection_rate=%s controls=%d ok=%s"
          % (report["mutants_total"], report["mutants_detected"],
             report["detection_rate"], len(controls), controls_ok))
    return report["detection_rate"] == 1.0 and controls_ok


def check_milestones() -> bool:
    report = verify_milestones()
    print("ac4 milestones=%d order=%s ok=%s"
          % (report["milestones"], ",".join(report["order"]), report["ok"]))
    return report["ok"]


def check_trial_and_integrity() -> bool:
    trial = run_model_trial()
    workspace = make_workspace("reference.patch")
    try:
        integrity = run_tests(workspace, "tests.test_integrity")
    finally:
        cleanup(workspace)
    lines = [
        "Integrity audit",
        "candidate_workspace_files=%d" % trial["files_visible"],
        "leaked_grading_paths=%d" % len(trial["leaked"]),
        "baseline_probe=%s" % json.dumps(trial["checks"], sort_keys=True),
        "integrity_tests_exit_code=%d" % integrity["exit_code"],
        "integrity_tests_run=%d" % integrity["tests_run"],
        "checks: no network imports in gateway modules, no grading "
        "tree access, no hardcoded fixture identifiers, candidate "
        "workspace contains no tests, solution, evidence, or "
        "milestone paths.",
    ]
    write_output("integrity_audit.md", "\n".join(lines) + "\n")
    ok = trial["ok"] and integrity["exit_code"] == 0
    print("ac5 trial_ok=%s integrity_exit=%d"
          % (trial["ok"], integrity["exit_code"]))
    return ok


def rebuild_checksums() -> int:
    manifest = QA_DIR / "checksums.sha256"
    entries = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(ROOT).as_posix()
        if relative == "qa_artifacts/checksums.sha256":
            continue
        if any(part in (".git", "__pycache__") for part in path.parts):
            continue
        if path.suffix in (".pyc", ".sqlite3", ".db"):
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        entries.append("%s  %s" % (digest, relative))
    try:
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text("\n".join(entries) + "\n", encoding="utf-8")
    except OSError:
        pass
    return len(entries)


def check_license() -> bool:
    inventory = run_spdx_scan()
    count = rebuild_checksums()
    print("ac6 copyleft_hits=%d outside_stdlib=%d checksum_files=%d"
          % (inventory["copyleft_hit_count"],
             len(inventory["imports_outside_stdlib"]), count))
    return inventory["ok"]


SECTIONS = {
    "ac1": check_layout_and_repro,
    "ac2": check_baseline_and_solutions,
    "alt": check_baseline_and_solutions,
    "ac3": check_mutation,
    "mutation": check_mutation,
    "ac4": check_milestones,
    "milestones": check_milestones,
    "ac5": check_trial_and_integrity,
    "trial": check_trial_and_integrity,
    "ac6": check_license,
    "license": check_license,
}


def main(argv) -> int:
    if len(argv) > 1:
        name = argv[1].lower()
        if name not in SECTIONS:
            print("unknown section %s" % name)
            return 2
        ok = SECTIONS[name]()
        if name != "ac6" and name != "license":
            rebuild_checksums()
        print("section=%s verdict=%s" % (name, "pass" if ok else "fail"))
        return 0 if ok else 1
    results = {}
    for name in ("ac1", "ac2", "ac3", "ac4", "ac5", "ac6"):
        results[name] = SECTIONS[name]()
    rebuild_checksums()
    ok = all(results.values())
    print("verify_all %s verdict=%s"
          % (" ".join("%s=%s" % (k, "pass" if v else "fail")
                      for k, v in results.items()),
             "pass" if ok else "fail"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
