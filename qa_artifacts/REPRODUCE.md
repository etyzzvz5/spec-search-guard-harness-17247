# Reproduction guide

Everything needed is inside this repository. The verification
script reads only files in the cloned tree, uses the Python 3.12
standard library, and needs no network access.

## Steps

1. Clone the repository and enter the directory.
2. Run: bash qa_artifacts/verify_all.sh
3. Compare the output with the expected block below.
4. Optionally verify the manifest: sha256sum -c qa_artifacts/checksums.sha256

## Expected output

    ac1 layout missing=0 reproducible=True state_digest=55da8f2f367b2967
    ac2 nop exit_code=1 tests=44 failures=24
    ac2 oracle exit_code=0 tests=44 failures=0
    ac2 alt_impl exit_code=0 tests=44 failures=0
    ac3 mutants=32 detected=32 detection_rate=1.0 controls=5 ok=True
    ac4 milestones=4 order=M1,M2,M3,M4 ok=True
    ac5 trial_ok=True integrity_exit=0
    ac6 copyleft_hits=0 outside_stdlib=0 checksum_files=58
    verify_all ac1=pass ac2=pass ac3=pass ac4=pass ac5=pass ac6=pass verdict=pass

Exit code is 0. Running the command a second time produces the
same output and a byte identical qa_artifacts/checksums.sha256,
because every evidence file is deterministic: no timestamps, no
durations, and no temporary paths are written into the outputs.

## Per clause commands

- bash qa_artifacts/verify_all.sh ac1 checks layout and seed digest.
- bash qa_artifacts/verify_all.sh ac2 runs baseline, reference, and
  alternative implementations against the 44 tests.
- bash qa_artifacts/verify_all.sh ac3 runs 32 mutants and 5
  negative controls.
- bash qa_artifacts/verify_all.sh ac4 replays milestone checkpoints
  in DAG order.
- bash qa_artifacts/verify_all.sh ac5 runs the isolated candidate
  trial and the integrity suite.
- bash qa_artifacts/verify_all.sh ac6 runs the license scan and
  refreshes the checksum manifest.

Two different digests appear in repro_digest.txt and they are not
meant to equal each other. The seed digest covers generated rows
only and must match across its two runs. The canonical state digest
in qa_artifacts/state_digest.json covers end to end task state
under the reference solution: golden top five results with scores,
the gateway page walk, redacted log rows, a signed cursor token
minted with a fixed probe key, and the seeded retention report.
It is computed twice per run and must match both times and the
committed value 55da8f2f367b2967 plus the remaining hex digits in
the file.

## Reading the baseline result

The untouched baseline fails 24 of 44 tests and passes the other
20. The 24 failures are exactly the defect tests: masking, tenant
isolation, cursor binding, physical retention removal, and the
gateway behaviours that depend on them. The 20 passes cover parts
that are already sound and must not regress: seed determinism,
category and stock filtering, tie breaking, plain text handling,
snapshot isolation, and the four integrity checks. A correct fix
turns the 24 failures green without breaking the 20 passes, which
is what the oracle and alternative runs show at 40 of 40.

## Container variant

docker compose run verifier runs the identical command inside the
pinned python:3.12-slim image with networking disabled, 2 CPU, and
a 4 GB memory limit. The script itself calls no external diff or
version control binary; solution/apply_patch.py applies the
unified diffs in pure Python.
