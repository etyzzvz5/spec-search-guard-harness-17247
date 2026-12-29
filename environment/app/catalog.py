"""Deterministic synthetic catalog for the search gateway task.

All rows are generated locally from a fixed seed. No production rows,
no personal data, and no external service are involved. The catalog is
shared by the baseline, the reference solution, and the alternative
solution, so ranking differences can only come from the recall logic.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
from dataclasses import dataclass

TENANTS = ("shop-a", "shop-b", "shop-c")
CATEGORIES = ("shoes", "bags", "watches", "jackets", "hats")
TITLE_WORDS = (
    "trail", "urban", "classic", "sport", "lite", "pro", "retro", "flex",
    "metro", "alpine", "canvas", "leather", "mesh", "wool", "denim",
)
VECTOR_DIM = 8
DEFAULT_SEED = 417247


@dataclass(frozen=True)
class Product:
    tenant_id: str
    sku: str
    title: str
    category: str
    vector: tuple
    stock: int
    updated_at: int

    def as_dict(self) -> dict:
        return {
            "tenant_id": self.tenant_id,
            "sku": self.sku,
            "title": self.title,
            "category": self.category,
            "vector": list(self.vector),
            "stock": self.stock,
            "updated_at": self.updated_at,
        }


def _unit_vector(rng: random.Random) -> tuple:
    raw = [rng.uniform(-1.0, 1.0) for _ in range(VECTOR_DIM)]
    norm = math.sqrt(sum(v * v for v in raw)) or 1.0
    return tuple(round(v / norm, 6) for v in raw)


def build_catalog(seed: int = DEFAULT_SEED, per_tenant: int = 300) -> list:
    """Build the synthetic catalog. Same seed, same rows, every run."""
    rng = random.Random(seed)
    products = []
    for tenant in TENANTS:
        for index in range(per_tenant):
            category = CATEGORIES[index % len(CATEGORIES)]
            title = "%s %s %s" % (
                TITLE_WORDS[rng.randrange(len(TITLE_WORDS))],
                TITLE_WORDS[rng.randrange(len(TITLE_WORDS))],
                category[:-1],
            )
            products.append(
                Product(
                    tenant_id=tenant,
                    sku="%s-%04d" % (tenant, index),
                    title=title,
                    category=category,
                    vector=_unit_vector(rng),
                    stock=0 if index % 17 == 0 else 1 + (index % 9),
                    updated_at=1700000000 + index * 3600,
                )
            )
    return products


def catalog_digest(products) -> str:
    rows = [p.as_dict() for p in products]
    blob = json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(blob).hexdigest()


def golden_queries() -> list:
    """Fixed query vectors with the tenant each one belongs to."""
    rng = random.Random(DEFAULT_SEED + 7)
    queries = []
    for tenant in TENANTS:
        for slot in range(4):
            queries.append(
                {
                    "tenant_id": tenant,
                    "query_text": "golden %s %d" % (tenant, slot),
                    "vector": _unit_vector(rng),
                    "category": CATEGORIES[slot % len(CATEGORIES)],
                }
            )
    return queries
