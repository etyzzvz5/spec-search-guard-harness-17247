"""Query log redaction.

Baseline state: records are written exactly as received. Mailbox
addresses and phone numbers typed into the search box therefore land
in the log in plain text, which is defect one of this task.
"""

from __future__ import annotations


def redact_text(text: str) -> str:
    """Return the text prepared for the query log."""
    return text


def redact_record(record: dict) -> dict:
    """Return a copy of a log record prepared for storage."""
    return dict(record)
