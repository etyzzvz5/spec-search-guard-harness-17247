# spec-search-guard-harness

Harbor task package for search and recommendation hardening. The
scenario is a multi tenant product search gateway with four coupled
defects: plain text identifiers in query logs, cross tenant recall
leakage, forgeable pagination cursors, and a retention job that
flags rows instead of deleting them.

Verify everything offline with one command:

    bash qa_artifacts/verify_all.sh

The script uses the Python 3.12 standard library only, needs no
network, and runs in a clean `python:3.12-slim` container. It
replays seed reproduction, the empty submission, the reference
solution, an alternative solution, mutation testing, negative
controls, milestone checkpoints, an isolated candidate trial, and
the license scan, then refreshes `qa_artifacts/checksums.sha256`.
Single clauses run as `bash qa_artifacts/verify_all.sh ac1` through
`ac6`. `qa_artifacts/REPRODUCE.md` lists the expected output verbatim
and explains how to read the baseline result.

Layout, mapped to the acceptance clauses:

- `instruction.md` and `task.yaml` declare the task, seed 417247,
  900 catalog rows, 4000 query log rows, 2 CPU and 4 GB limits.
- `environment/` holds the broken gateway, the deterministic seed
  generator, and the Postgres schema for the compose variant. The
  candidate image copies only this tree plus the instruction.
- `solution/reference.patch` and `solution/alt_impl.patch` are two
  distinct correct implementations. `solution/solve.sh` applies the
  reference with `solution/apply_patch.py`, a pure Python unified
  diff applier, so no external diff tooling is required.
- `tests/` holds the behaviour and integrity suites, 44 tests in
  total, written against observable behaviour only.
- `qa_artifacts/` holds the verification entry point and its
  evidence: nop, oracle, and alternative results, the mutation
  report, negative controls, checkpoint replay, trial log,
  integrity audit, license scan, and the checksum manifest.
- `milestones/DAG.json` gives the four milestone dependency graph
  with checkpoint directories, and `milestones/trace.jsonl` records
  timing and integer token estimates per milestone.
- `docs/LICENSE_PROVENANCE.md` states origin and licensing. All
  code and synthetic data are original, delivered under MIT, with
  training and evaluation use permitted.

With Docker available, `docker compose run verifier` runs the same
verification inside the pinned slim image with networking disabled.
