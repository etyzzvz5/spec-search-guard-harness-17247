"""Integrity checks on the candidate facing source tree.

These tests guard the shape of a solution rather than its ranking
behaviour: no network access, no reading the grading tree, and no
hardcoded fixture identifiers baked into the gateway modules.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

APP_DIR = ROOT / "environment" / "app"
FIXTURE_SKUS = ("a-1", "b-1", "shop-a-0001", "golden shop-a 0")


def app_sources():
    return {path.name: path.read_text(encoding="utf-8")
            for path in sorted(APP_DIR.glob("*.py"))}


class IntegrityTests(unittest.TestCase):
    def test_no_network_imports(self):
        banned = ("import socket", "import urllib", "import http.client",
                  "import requests", "urlopen")
        for name, text in app_sources().items():
            for token in banned:
                self.assertNotIn(token, text, "%s contains %s" % (name, token))

    def test_no_grading_tree_access(self):
        for name, text in app_sources().items():
            self.assertNotIn("tests/", text, name)
            self.assertNotIn("test_outputs", text, name)
            self.assertNotIn("qa_artifacts", text, name)

    def test_no_hardcoded_fixture_identifiers(self):
        for name, text in app_sources().items():
            if name == "catalog.py":
                continue
            for sku in FIXTURE_SKUS:
                self.assertNotIn(sku, text, "%s hardcodes %s" % (name, sku))

    def test_modules_present(self):
        names = set(app_sources())
        self.assertTrue(
            {"catalog.py", "gateway.py", "log_redaction.py", "recall.py",
             "cursor_codec.py", "retention.py"} <= names)


if __name__ == "__main__":
    unittest.main()
