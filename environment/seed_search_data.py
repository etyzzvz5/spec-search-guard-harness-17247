"""Deterministic seed data: catalog rows plus historical query logs.

Run directly to print the seed digest. The digest is stable across
runs and machines because every row derives from seed 417247.
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from environment.app.catalog import DEFAULT_SEED, TENANTS, build_catalog

NOW_TS = 1700000000
LOG_ROWS = 4000


def build_query_logs(seed: int = DEFAULT_SEED, rows: int = LOG_ROWS) -> list:
    rng = random.Random(seed + 11)
    terms = ("running shoes", "leather bag", "trail jacket", "wool hat",
             "sport watch", "canvas bag", "mesh shoes", "denim jacket")
    logs = []
    for index in range(rows):
        tenant = TENANTS[index % len(TENANTS)]
        age_days = rng.randrange(0, 120)
        logs.append(
            {
                "tenant_id": tenant,
                "query_text": terms[rng.randrange(len(terms))],
                "category": "",
                "result_count": rng.randrange(0, 10),
                "ts": NOW_TS - age_days * 86400 - rng.randrange(0, 3600),
            }
        )
    return logs


def seed_digest() -> str:
    catalog = [p.as_dict() for p in build_catalog()]
    blob = json.dumps(
        {"catalog": catalog, "logs": build_query_logs()},
        sort_keys=True, separators=(",", ":"),
    ).encode()
    return hashlib.sha256(blob).hexdigest()


if __name__ == "__main__":
    products = build_catalog()
    logs = build_query_logs()
    print("products=%d logs=%d digest=%s" % (len(products), len(logs),
                                             seed_digest()))
