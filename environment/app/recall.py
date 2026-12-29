"""Vector recall over the product catalog.

Baseline state: every tenant is ranked together and the tenant check
is skipped entirely, so one shop can surface another shop's products.
That cross tenant leakage is defect two of this task.
"""

from __future__ import annotations

import math


def cosine(left, right) -> float:
    dot = sum(a * b for a, b in zip(left, right))
    lnorm = math.sqrt(sum(a * a for a in left)) or 1.0
    rnorm = math.sqrt(sum(b * b for b in right)) or 1.0
    return dot / (lnorm * rnorm)


def search(products, tenant_id, query_vector, top_k=10, category=None):
    """Rank products for one tenant. Returns a list of result dicts."""
    scored = []
    for product in products:
        if product.stock <= 0:
            continue
        if category is not None and product.category != category:
            continue
        scored.append((cosine(query_vector, product.vector), product))
    scored.sort(key=lambda item: (-item[0], item[1].sku))
    results = []
    for score, product in scored[:top_k]:
        results.append(
            {
                "sku": product.sku,
                "tenant_id": product.tenant_id,
                "title": product.title,
                "category": product.category,
                "score": round(score, 6),
            }
        )
    return results
