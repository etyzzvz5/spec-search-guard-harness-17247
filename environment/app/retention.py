"""Query log retention.

Baseline state: the retention job only flags expired rows. The rows
stay in the store forever, so the retention promise is never actually
kept. That is defect four of this task.
"""

from __future__ import annotations

import threading

SECONDS_PER_DAY = 86400


class QueryLogStore:
    """In memory stand-in for the query log table."""

    def __init__(self, records=None):
        self._records = list(records or [])
        self._lock = threading.Lock()

    def append(self, record: dict) -> None:
        with self._lock:
            self._records.append(dict(record))

    def snapshot(self) -> tuple:
        with self._lock:
            return tuple(dict(r) for r in self._records)

    def __len__(self) -> int:
        with self._lock:
            return len(self._records)

    def purge_expired(self, now_ts: int, retention_days: int,
                      batch_size: int = 500) -> dict:
        cutoff = now_ts - retention_days * SECONDS_PER_DAY
        marked = 0
        with self._lock:
            for record in self._records:
                if record.get("ts", 0) < cutoff:
                    record["expired"] = True
                    marked += 1
            kept = len(self._records)
        return {"removed": 0, "marked": marked, "kept": kept, "batches": 0,
                "removed_by_tenant": {}}
