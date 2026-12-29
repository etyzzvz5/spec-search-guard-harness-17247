"""Pagination cursor encoding.

Baseline state: the cursor is plain base64 JSON. Anyone can decode
it, change the offset, and re-encode it, and a cursor minted for one
tenant or one query is accepted for any other. That forgeable cursor
is defect three of this task.
"""

from __future__ import annotations

import base64
import json


def encode_cursor(payload: dict, signing_key: bytes) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(token: str, signing_key: bytes, tenant_id: str,
                  query_fingerprint: str) -> dict:
    padded = token + "=" * (-len(token) % 4)
    raw = base64.urlsafe_b64decode(padded.encode())
    return json.loads(raw.decode())
