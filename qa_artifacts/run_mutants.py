"""Mutation testing over the reference solution.

Each mutant is one small textual change to a reference module. The
full behaviour suite runs against every mutant in an isolated copy.
A mutant counts as detected when the suite fails. Field names use
the neutral detected and detection_rate wording.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_lib import cleanup, make_workspace, run_tests, write_output

# id, module, description, old text, new text
MUTANTS = [
    ("MUT-01", "log_redaction.py", "mailbox masking removed",
     "masked = EMAIL_RE.sub(_mask_email, text)", "masked = text"),
    ("MUT-02", "log_redaction.py", "phone masking removed",
     "masked = PHONE_RE.sub(_mask_phone, masked)", "masked = masked"),
    ("MUT-03", "log_redaction.py", "whole query replaced, terms lost",
     "return masked", "return '***'"),
    ("MUT-04", "log_redaction.py", "identity fields skipped",
     "for field in IDENTITY_FIELDS:", "for field in ():"),
    ("MUT-05", "log_redaction.py", "query text stored raw in record",
     'cleaned["query_text"] = redact_text(cleaned["query_text"])',
     'cleaned["query_text"] = cleaned["query_text"]'),
    ("MUT-06", "log_redaction.py", "mailbox mask returns the original",
     'return "%s***@%s***.%s" % (match.group(1), match.group(2), '
     'match.group(3))',
     "return match.group(0)"),
    ("MUT-07", "recall.py", "tenant predicate removed",
     "if product.tenant_id != tenant_id:", "if False:"),
    ("MUT-08", "recall.py", "stock check removed",
     "if product.stock <= 0:", "if False:"),
    ("MUT-09", "recall.py", "category check removed",
     "if category is not None and product.category != category:",
     "if False:"),
    ("MUT-10", "recall.py", "ranking order inverted",
     "scored.sort(key=lambda item: (-item[0], item[1].sku))",
     "scored.sort(key=lambda item: (item[0], item[1].sku))"),
    ("MUT-11", "recall.py", "tie break reversed",
     "scored.sort(key=lambda item: (-item[0], item[1].sku))",
     "scored.sort(key=lambda item: (-item[0], "
     "tuple(-ord(c) for c in item[1].sku)))"),
    ("MUT-12", "recall.py", "page size off by one",
     "scored[:top_k]", "scored[:top_k - 1]"),
    ("MUT-13", "recall.py", "reported score negated",
     '"score": round(score, 6),', '"score": round(-score, 6),'),
    ("MUT-14", "cursor_codec.py", "signature check skipped",
     "if not hmac.compare_digest(signature, expected):", "if False:"),
    ("MUT-15", "cursor_codec.py", "tenant binding skipped",
     'if payload.get("tenant_id") != tenant_id:', "if False:"),
    ("MUT-16", "cursor_codec.py", "query binding skipped",
     'if payload.get("query_fingerprint") != query_fingerprint:',
     "if False:"),
    ("MUT-17", "cursor_codec.py", "offset validation skipped",
     "if not isinstance(offset, int) or offset < 0:", "if False:"),
    ("MUT-18", "cursor_codec.py", "cursor signed with an empty key",
     'return body + "." + _sign(body, signing_key)',
     'return body + "." + _sign(body, b"")'),
    ("MUT-19", "cursor_codec.py", "decoded offset shifted by one",
     "return payload",
     'return dict(payload, offset=payload["offset"] + 1)'),
    ("MUT-20", "cursor_codec.py", "offset dropped from payload",
     "raw = json.dumps(payload, sort_keys=True, "
     "separators=(\",\", \":\")).encode()",
     "raw = json.dumps({k: v for k, v in payload.items() "
     "if k != 'offset'}, sort_keys=True, "
     "separators=(\",\", \":\")).encode()"),
    ("MUT-21", "retention.py", "cutoff row treated as expired",
     'expired = [r for r in self._records if r.get("ts", 0) < cutoff]',
     'expired = [r for r in self._records if r.get("ts", 0) <= cutoff]'),
    ("MUT-22", "retention.py", "expired rows kept in the store",
     'kept = [r for r in self._records if r.get("ts", 0) >= cutoff]',
     "kept = list(self._records)"),
    ("MUT-23", "retention.py", "batch count never advances",
     "batches += 1", "batches += 0"),
    ("MUT-24", "retention.py", "per tenant counts never advance",
     "removed_by_tenant.get(tenant, 0) + 1",
     "removed_by_tenant.get(tenant, 0)"),
    ("MUT-25", "retention.py", "batch size validation skipped",
     "if batch_size <= 0:", "if False:"),
    ("MUT-26", "retention.py", "purge result never published",
     "self._records = kept", "self._records = self._records"),
    ("MUT-27", "retention.py", "cutoff computed in the wrong direction",
     "cutoff = now_ts - retention_days * SECONDS_PER_DAY",
     "cutoff = now_ts + retention_days * SECONDS_PER_DAY"),
    ("MUT-28", "retention.py", "snapshot shares live row dicts",
     "return tuple(dict(r) for r in self._records)",
     "return tuple(self._records)"),
    ("MUT-29", "recall.py", "category predicate inverted",
     "if category is not None and product.category != category:",
     "if category is not None and product.category == category:"),
    ("MUT-30", "log_redaction.py", "phone mask exposes the middle digits",
     'return "%s****%s" % (match.group(1), match.group(3))',
     'return "%s****%s" % (match.group(1), match.group(2))'),
    ("MUT-31", "cursor_codec.py", "verification uses an empty key",
     "expected = _sign(body, signing_key)",
     'expected = _sign(body, b"")'),
    ("MUT-32", "retention.py", "removed count reports kept rows",
     '"removed": len(expired),', '"removed": len(kept),'),
]


def run_mutants() -> dict:
    template = make_workspace("reference.patch")
    results = []
    try:
        for mutant_id, module, description, old, new in MUTANTS:
            workspace = make_workspace()
            try:
                shutil.rmtree(workspace)
                shutil.copytree(template, workspace)
                target = workspace / "environment" / "app" / module
                text = target.read_text(encoding="utf-8")
                if old not in text:
                    results.append({
                        "id": mutant_id, "module": module,
                        "description": description, "detected": False,
                        "error": "anchor text not found",
                        "failing_tests": [],
                    })
                    continue
                target.write_text(text.replace(old, new, 1),
                                  encoding="utf-8")
                outcome = run_tests(workspace)
                results.append({
                    "id": mutant_id,
                    "module": module,
                    "description": description,
                    "detected": outcome["exit_code"] != 0,
                    "exit_code": outcome["exit_code"],
                    "failing_tests": outcome["failures"],
                })
            finally:
                cleanup(workspace)
    finally:
        cleanup(template)
    detected = sum(1 for row in results if row["detected"])
    report = {
        "mutants_total": len(results),
        "mutants_detected": detected,
        "detection_rate": round(detected / len(results), 4) if results else 0,
        "results": results,
    }
    write_output("mutation_report.json",
                 json.dumps(report, indent=2, sort_keys=True) + "\n")
    return report


if __name__ == "__main__":
    summary = run_mutants()
    print("mutants=%d detected=%d detection_rate=%s"
          % (summary["mutants_total"], summary["mutants_detected"],
             summary["detection_rate"]))
    raise SystemExit(0 if summary["detection_rate"] == 1.0 else 1)
