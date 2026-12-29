"""Search gateway that wires logging, recall, and pagination together.

The gateway itself is structurally sound. Its behaviour is only as
safe as the four modules it calls, which is why the fixes land in
log_redaction, recall, cursor_codec, and retention rather than here.
"""

from __future__ import annotations

import hashlib

from . import cursor_codec, log_redaction, recall

DEFAULT_CLOCK = 1700000000


def query_fingerprint(tenant_id: str, query_text: str, category) -> str:
    blob = "%s|%s|%s" % (tenant_id, query_text.strip().lower(), category or "")
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


class SearchGateway:
    def __init__(self, products, log_store, signing_key: bytes,
                 clock=lambda: DEFAULT_CLOCK):
        self.products = list(products)
        self.log_store = log_store
        self.signing_key = signing_key
        self.clock = clock

    def search(self, tenant_id, query_text, query_vector, page_size=10,
               cursor=None, category=None):
        fingerprint = query_fingerprint(tenant_id, query_text, category)
        offset = 0
        if cursor is not None:
            payload = cursor_codec.decode_cursor(
                cursor, self.signing_key, tenant_id, fingerprint)
            offset = int(payload["offset"])
        ranked = recall.search(
            self.products, tenant_id, query_vector,
            top_k=offset + page_size + 1, category=category)
        page = ranked[offset:offset + page_size]
        has_more = len(ranked) > offset + page_size
        next_cursor = None
        if has_more:
            next_cursor = cursor_codec.encode_cursor(
                {
                    "tenant_id": tenant_id,
                    "query_fingerprint": fingerprint,
                    "offset": offset + page_size,
                    "last_sku": page[-1]["sku"] if page else "",
                },
                self.signing_key,
            )
        record = log_redaction.redact_record(
            {
                "tenant_id": tenant_id,
                "query_text": query_text,
                "category": category or "",
                "result_count": len(page),
                "ts": int(self.clock()),
            }
        )
        self.log_store.append(record)
        return {"items": page, "next_cursor": next_cursor,
                "offset": offset, "page_size": page_size}
