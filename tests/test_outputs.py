"""Behaviour tests for the search gateway hardening task.

The suite is implementation agnostic. The reference solution and the
alternative solution both pass it, and the untouched baseline fails
it. Run with: python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from environment.app import cursor_codec, log_redaction, recall
from environment.app.catalog import Product, build_catalog, catalog_digest
from environment.app.gateway import SearchGateway, query_fingerprint
from environment.app.retention import QueryLogStore
from environment.seed_search_data import build_query_logs, seed_digest

KEY = b"unit-test-signing-key-17247"
NOW = 1700000000
DAY = 86400


def product(tenant, sku, vector, category="shoes", stock=3):
    return Product(tenant_id=tenant, sku=sku, title="item " + sku,
                   category=category, vector=tuple(vector), stock=stock,
                   updated_at=NOW)


class RedactionTests(unittest.TestCase):
    def test_email_is_masked(self):
        out = log_redaction.redact_text("order for alice@example.com today")
        self.assertNotIn("alice@example.com", out)
        self.assertIn("a***@e***.com", out)

    def test_phone_is_masked(self):
        out = log_redaction.redact_text("call 13812345678 about shoes")
        self.assertNotIn("13812345678", out)
        self.assertIn("138****78", out)

    def test_query_terms_survive(self):
        out = log_redaction.redact_text(
            "running shoes alice@example.com 13812345678")
        self.assertTrue(out.startswith("running shoes "))
        self.assertIn("running", out)
        self.assertIn("shoes", out)

    def test_record_identity_fields_masked(self):
        record = {"tenant_id": "shop-a", "query_text": "trail shoes",
                  "user_email": "bob@shop.example.org",
                  "phone": "13998765432", "ts": NOW}
        cleaned = log_redaction.redact_record(record)
        self.assertNotIn("bob@shop.example.org", str(cleaned))
        self.assertNotIn("13998765432", str(cleaned))
        self.assertEqual(cleaned["tenant_id"], "shop-a")
        self.assertEqual(cleaned["query_text"], "trail shoes")
        self.assertEqual(record["user_email"], "bob@shop.example.org")

    def test_redaction_is_idempotent(self):
        once = log_redaction.redact_text("mail alice@example.com 13812345678")
        twice = log_redaction.redact_text(once)
        self.assertEqual(once, twice)

    def test_plain_text_unchanged(self):
        self.assertEqual(log_redaction.redact_text("wool hat size 42"),
                         "wool hat size 42")


class RecallTests(unittest.TestCase):
    def setUp(self):
        self.query = (1.0, 0.0, 0.0)
        self.products = [
            product("shop-a", "a-1", (1.0, 0.0, 0.0)),
            product("shop-a", "a-2", (0.8, 0.6, 0.0)),
            product("shop-a", "a-3", (0.0, 1.0, 0.0)),
            product("shop-b", "b-1", (1.0, 0.0, 0.0)),
            product("shop-b", "b-2", (0.99, 0.1, 0.0)),
            product("shop-c", "c-1", (0.98, 0.2, 0.0)),
        ]

    def test_no_cross_tenant_rows(self):
        results = recall.search(self.products, "shop-a", self.query, top_k=10)
        self.assertTrue(results)
        self.assertTrue(all(r["tenant_id"] == "shop-a" for r in results))
        self.assertEqual([r["sku"] for r in results], ["a-1", "a-2", "a-3"])

    def test_tenant_page_not_starved_by_neighbours(self):
        crowded = [product("shop-b", "b-%02d" % i, (1.0, 0.0, 0.0))
                   for i in range(20)]
        crowded += [product("shop-a", "a-%02d" % i, (0.6, 0.8, 0.0))
                    for i in range(5)]
        results = recall.search(crowded, "shop-a", self.query, top_k=5)
        self.assertEqual(len(results), 5)
        self.assertTrue(all(r["tenant_id"] == "shop-a" for r in results))

    def test_out_of_stock_excluded(self):
        rows = [product("shop-a", "a-1", (1.0, 0.0, 0.0), stock=0),
                product("shop-a", "a-2", (0.8, 0.6, 0.0), stock=2)]
        results = recall.search(rows, "shop-a", self.query, top_k=10)
        self.assertEqual([r["sku"] for r in results], ["a-2"])

    def test_category_filter(self):
        rows = [product("shop-a", "a-1", (1.0, 0.0, 0.0), category="bags"),
                product("shop-a", "a-2", (0.8, 0.6, 0.0), category="shoes")]
        results = recall.search(rows, "shop-a", self.query, top_k=10,
                                category="shoes")
        self.assertEqual([r["sku"] for r in results], ["a-2"])

    def test_tie_break_by_sku(self):
        rows = [product("shop-a", "a-9", (1.0, 0.0, 0.0)),
                product("shop-a", "a-1", (1.0, 0.0, 0.0)),
                product("shop-a", "a-5", (1.0, 0.0, 0.0))]
        results = recall.search(rows, "shop-a", self.query, top_k=10)
        self.assertEqual([r["sku"] for r in results], ["a-1", "a-5", "a-9"])

    def test_top_k_respected_and_scores_descend(self):
        results = recall.search(self.products, "shop-a", self.query, top_k=2)
        self.assertEqual(len(results), 2)
        self.assertGreaterEqual(results[0]["score"], results[1]["score"])
        self.assertEqual(results[0]["score"], 1.0)

    def test_top_k_zero_returns_empty(self):
        self.assertEqual(
            recall.search(self.products, "shop-a", self.query, top_k=0), [])

    def test_unknown_tenant_gets_empty_page(self):
        self.assertEqual(
            recall.search(self.products, "shop-z", self.query, top_k=5), [])

    def test_seeded_catalog_isolation(self):
        catalog = build_catalog(per_tenant=60)
        for tenant in ("shop-a", "shop-b", "shop-c"):
            results = recall.search(catalog, tenant, (0.5,) * 8, top_k=10)
            self.assertEqual(len(results), 10)
            self.assertTrue(all(r["tenant_id"] == tenant for r in results))


class CursorTests(unittest.TestCase):
    def payload(self, offset=10):
        return {"tenant_id": "shop-a", "query_fingerprint": "fp-1",
                "offset": offset, "last_sku": "a-9"}

    def test_round_trip(self):
        token = cursor_codec.encode_cursor(self.payload(), KEY)
        decoded = cursor_codec.decode_cursor(token, KEY, "shop-a", "fp-1")
        self.assertEqual(decoded["offset"], 10)
        self.assertEqual(decoded["tenant_id"], "shop-a")

    def test_edited_payload_rejected(self):
        token = cursor_codec.encode_cursor(self.payload(), KEY)
        forged = ("A" if token[3] != "A" else "B")
        tampered = token[:3] + forged + token[4:]
        with self.assertRaises(ValueError):
            cursor_codec.decode_cursor(tampered, KEY, "shop-a", "fp-1")

    def test_wrong_key_rejected(self):
        token = cursor_codec.encode_cursor(self.payload(), KEY)
        with self.assertRaises(ValueError):
            cursor_codec.decode_cursor(token, b"other-key", "shop-a", "fp-1")

    def test_cross_tenant_replay_rejected(self):
        token = cursor_codec.encode_cursor(self.payload(), KEY)
        with self.assertRaises(ValueError):
            cursor_codec.decode_cursor(token, KEY, "shop-b", "fp-1")

    def test_cross_query_replay_rejected(self):
        token = cursor_codec.encode_cursor(self.payload(), KEY)
        with self.assertRaises(ValueError):
            cursor_codec.decode_cursor(token, KEY, "shop-a", "fp-2")

    def test_malformed_token_rejected(self):
        for bad in ("", "not-a-cursor", "a.b.c", "...."):
            with self.assertRaises(ValueError):
                cursor_codec.decode_cursor(bad, KEY, "shop-a", "fp-1")

    def test_negative_offset_rejected(self):
        token = cursor_codec.encode_cursor(self.payload(offset=-5), KEY)
        with self.assertRaises(ValueError):
            cursor_codec.decode_cursor(token, KEY, "shop-a", "fp-1")

    def test_plain_base64_forgery_rejected(self):
        import base64
        import json
        raw = json.dumps(self.payload(offset=999)).encode()
        forged = base64.urlsafe_b64encode(raw).decode().rstrip("=")
        with self.assertRaises(ValueError):
            cursor_codec.decode_cursor(forged, KEY, "shop-a", "fp-1")


class RetentionTests(unittest.TestCase):
    def store(self):
        rows = [
            {"tenant_id": "shop-a", "query_text": "old", "ts": NOW - 40 * DAY},
            {"tenant_id": "shop-b", "query_text": "older", "ts": NOW - 90 * DAY},
            {"tenant_id": "shop-a", "query_text": "edge", "ts": NOW - 30 * DAY},
            {"tenant_id": "shop-a", "query_text": "fresh", "ts": NOW - DAY},
        ]
        return QueryLogStore(rows)

    def test_expired_rows_physically_removed(self):
        store = self.store()
        report = store.purge_expired(NOW, retention_days=30)
        self.assertEqual(report["removed"], 2)
        self.assertEqual(len(store), 2)
        texts = [r["query_text"] for r in store.snapshot()]
        self.assertNotIn("old", texts)
        self.assertNotIn("older", texts)

    def test_cutoff_row_is_kept(self):
        store = self.store()
        store.purge_expired(NOW, retention_days=30)
        texts = [r["query_text"] for r in store.snapshot()]
        self.assertIn("edge", texts)
        self.assertIn("fresh", texts)

    def test_batch_counting_and_tenant_counts(self):
        rows = [{"tenant_id": "shop-a", "query_text": "x%d" % i,
                 "ts": NOW - 60 * DAY} for i in range(7)]
        rows += [{"tenant_id": "shop-b", "query_text": "y%d" % i,
                  "ts": NOW - 60 * DAY} for i in range(3)]
        store = QueryLogStore(rows)
        report = store.purge_expired(NOW, retention_days=30, batch_size=4)
        self.assertEqual(report["removed"], 10)
        self.assertEqual(report["batches"], 3)
        self.assertEqual(report["removed_by_tenant"],
                         {"shop-a": 7, "shop-b": 3})
        self.assertEqual(report["kept"], 0)

    def test_nothing_expired_is_a_no_op(self):
        store = QueryLogStore([{"tenant_id": "shop-a", "query_text": "new",
                                "ts": NOW}])
        report = store.purge_expired(NOW, retention_days=30)
        self.assertEqual(report["removed"], 0)
        self.assertEqual(report["batches"], 0)
        self.assertEqual(len(store), 1)

    def test_snapshot_consistent_during_purge(self):
        rows = [{"tenant_id": "shop-a", "query_text": "old%d" % i,
                 "ts": NOW - 60 * DAY} for i in range(200)]
        rows += [{"tenant_id": "shop-a", "query_text": "new%d" % i,
                  "ts": NOW} for i in range(50)]
        store = QueryLogStore(rows)
        observed = []

        def reader():
            for _ in range(200):
                observed.append(len(store.snapshot()))

        thread = threading.Thread(target=reader)
        thread.start()
        store.purge_expired(NOW, retention_days=30, batch_size=10)
        thread.join()
        self.assertTrue(set(observed) <= {250, 50})
        self.assertEqual(len(store), 50)

    def test_invalid_batch_size_rejected(self):
        with self.assertRaises(ValueError):
            self.store().purge_expired(NOW, retention_days=30, batch_size=0)
        with self.assertRaises(ValueError):
            self.store().purge_expired(NOW, retention_days=30, batch_size=-1)

    def test_snapshot_is_isolated_from_store(self):
        store = self.store()
        snap = store.snapshot()
        snap[0]["query_text"] = "tampered"
        self.assertNotIn("tampered",
                         [r["query_text"] for r in store.snapshot()])


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.products = [product("shop-a", "a-%02d" % i,
                                 (1.0 - i * 0.01, i * 0.01, 0.0))
                         for i in range(12)]
        self.products += [product("shop-b", "b-%02d" % i, (1.0, 0.0, 0.0))
                          for i in range(12)]
        self.store = QueryLogStore()
        self.gateway = SearchGateway(self.products, self.store, KEY)

    def test_search_logs_redacted_query(self):
        self.gateway.search("shop-a", "shoes alice@example.com 13812345678",
                            (1.0, 0.0, 0.0), page_size=3)
        logged = self.store.snapshot()[-1]["query_text"]
        self.assertNotIn("alice@example.com", logged)
        self.assertNotIn("13812345678", logged)
        self.assertIn("shoes", logged)

    def test_pagination_walks_full_result_set_once(self):
        seen = []
        cursor = None
        for _ in range(10):
            page = self.gateway.search("shop-a", "shoes", (1.0, 0.0, 0.0),
                                       page_size=5, cursor=cursor)
            seen.extend(item["sku"] for item in page["items"])
            cursor = page["next_cursor"]
            if cursor is None:
                break
        self.assertEqual(len(seen), 12)
        self.assertEqual(len(set(seen)), 12)
        self.assertTrue(all(sku.startswith("a-") for sku in seen))

    def test_cursor_from_other_tenant_rejected_by_gateway(self):
        page = self.gateway.search("shop-a", "shoes", (1.0, 0.0, 0.0),
                                   page_size=5)
        with self.assertRaises(ValueError):
            self.gateway.search("shop-b", "shoes", (1.0, 0.0, 0.0),
                                page_size=5, cursor=page["next_cursor"])

    def test_fingerprint_binds_query_text(self):
        self.assertNotEqual(query_fingerprint("shop-a", "shoes", None),
                            query_fingerprint("shop-a", "bags", None))


class SeedTests(unittest.TestCase):
    def test_catalog_digest_stable(self):
        self.assertEqual(catalog_digest(build_catalog(per_tenant=30)),
                         catalog_digest(build_catalog(per_tenant=30)))

    def test_seed_digest_stable_and_counts(self):
        self.assertEqual(seed_digest(), seed_digest())
        self.assertEqual(len(build_catalog()), 900)
        self.assertEqual(len(build_query_logs()), 4000)


if __name__ == "__main__":
    unittest.main()
