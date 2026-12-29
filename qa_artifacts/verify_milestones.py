"""Verify the milestone DAG, checkpoints, and trace records.

Checks that the graph is acyclic, every checkpoint directory named
in the DAG exists with a state file, trace token fields are plain
integers, and each milestone test subset passes against the
reference solution in the order the DAG declares.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_lib import ROOT, cleanup, make_workspace, run_tests, write_output

MILESTONE_TESTS = {
    "M1": "tests.test_outputs.RedactionTests",
    "M2": "tests.test_outputs.RecallTests",
    "M3": "tests.test_outputs.CursorTests",
    "M4": "tests.test_outputs.RetentionTests",
}


def load_dag() -> dict:
    path = ROOT / "milestones" / "DAG.json"
    return json.loads(path.read_text(encoding="utf-8"))


def topo_order(nodes) -> list:
    order = []
    state = {}

    def visit(node_id, trail):
        if state.get(node_id) == "done":
            return
        if state.get(node_id) == "open":
            raise ValueError("cycle in milestone DAG: %s" % trail)
        state[node_id] = "open"
        node = next(n for n in nodes if n["id"] == node_id)
        for dependency in node.get("depends_on", []):
            visit(dependency, trail + [node_id])
        state[node_id] = "done"
        order.append(node_id)

    for node in nodes:
        visit(node["id"], [])
    return order


def verify_milestones() -> dict:
    dag = load_dag()
    nodes = dag["milestones"]
    order = topo_order(nodes)
    problems = []
    for node in nodes:
        checkpoint = ROOT / "milestones" / node["checkpoint_dir"]
        if not checkpoint.is_dir():
            problems.append("%s checkpoint dir missing" % node["id"])
            continue
        state_file = checkpoint / "state.json"
        if not state_file.is_file():
            problems.append("%s state.json missing" % node["id"])
            continue
        state = json.loads(state_file.read_text(encoding="utf-8"))
        if state.get("milestone") != node["id"]:
            problems.append("%s state milestone mismatch" % node["id"])
        if state.get("status") != "complete":
            problems.append("%s state not complete" % node["id"])
    trace_path = ROOT / "milestones" / "trace.jsonl"
    trace_rows = [json.loads(line) for line in
                  trace_path.read_text(encoding="utf-8").splitlines()
                  if line.strip()]
    for row in trace_rows:
        for field in ("wait_ms", "input_tokens", "output_tokens"):
            value = row.get(field)
            if not isinstance(value, int) or isinstance(value, bool) \
                    or value < 0:
                problems.append(
                    "trace field %s is not a non-negative integer" % field)
        if not isinstance(row.get("milestone_id"), str) \
                or not row["milestone_id"]:
            problems.append("trace milestone_id missing")
        stamp = row.get("timestamp")
        if not isinstance(stamp, str) or "T" not in stamp:
            problems.append("trace timestamp is not ISO8601")
    workspace = make_workspace("reference.patch")
    replay = []
    try:
        for node_id in order:
            outcome = run_tests(workspace, MILESTONE_TESTS[node_id])
            replay.append({
                "milestone": node_id,
                "test_class": MILESTONE_TESTS[node_id],
                "exit_code": outcome["exit_code"],
                "tests_run": outcome["tests_run"],
            })
            if outcome["exit_code"] != 0:
                problems.append("%s replay failed" % node_id)
    finally:
        cleanup(workspace)
    report = {
        "order": order,
        "milestones": len(nodes),
        "trace_rows": len(trace_rows),
        "replay": replay,
        "problems": problems,
        "ok": not problems,
    }
    write_output("milestones_report.json",
                 json.dumps(report, indent=2, sort_keys=True) + "\n")
    lines = ["checkpoint_replay order=%s" % ",".join(order)]
    for row in replay:
        lines.append("%s %s exit_code=%d tests_run=%d"
                     % (row["milestone"], row["test_class"],
                        row["exit_code"], row["tests_run"]))
    write_output("checkpoint_replay.txt", "\n".join(lines) + "\n")
    return report


if __name__ == "__main__":
    summary = verify_milestones()
    print("milestones=%d order=%s ok=%s"
          % (summary["milestones"], ",".join(summary["order"]),
             summary["ok"]))
    raise SystemExit(0 if summary["ok"] else 1)
