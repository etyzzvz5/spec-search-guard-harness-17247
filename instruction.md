# Search and recommendation hardening: multi tenant product search gateway

You maintain a product search gateway shared by several shops. A
compliance review found four coupled defects. Fix all four without
changing the public module signatures, and keep relevance ordering
intact.

## The four defects

1. Query logs store personal identifiers in plain text.
   `environment/app/log_redaction.py` returns records untouched, so a
   mailbox address or phone number typed into the search box is
   persisted verbatim.

2. Recall leaks across tenants.
   `environment/app/recall.py` ranks every tenant together, so one
   shop can surface another shop's products. Filtering after ranking
   is also wrong: a neighbour's rows can fill the page and starve
   this tenant's own results. The tenant predicate must scope the
   candidate set before scoring.

3. Pagination cursors can be forged.
   `environment/app/cursor_codec.py` emits plain base64 JSON. Anyone
   can edit the offset, and a cursor minted for one tenant or one
   query is accepted for any other.

4. Retention never deletes.
   `environment/app/retention.py` only flags expired rows. The rows
   stay forever, so the retention promise is not kept.

## Required behaviour

Redaction, in `log_redaction.py`:

- `redact_text` masks mailbox addresses as first character, three
  stars, at sign, first domain character, three stars, dot, top
  level domain. Example shape: `a***@e***.com`.
- `redact_text` masks an 11 digit mobile number starting with 1 and
  a second digit from 3 to 9 as first three digits, four stars, last
  two digits. Example shape: `138****78`.
- Ordinary query terms survive masking. Destroying the whole query
  is a failure, because the log feeds relevance analysis.
- `redact_record` returns a copy, masks `query_text` and the
  identity fields `user_email`, `email`, `phone`, `mobile`, and
  `contact`, and leaves other fields and the input record untouched.
- Masking is idempotent.

Recall, in `recall.py`:

- Only rows belonging to the requested tenant are candidates, and
  that scoping happens before scoring.
- Out of stock rows are excluded. When a category is given, only
  that category is returned.
- Ordering is cosine score descending, ties broken by sku ascending.
- `top_k` limits the page, `top_k` of zero returns an empty list,
  and an unknown tenant returns an empty list.
- Each result carries `sku`, `tenant_id`, `title`, `category`, and
  `score` rounded to six decimals.

Cursor, in `cursor_codec.py`:

- `encode_cursor(payload, signing_key)` returns an opaque token and
  `decode_cursor(token, signing_key, tenant_id, query_fingerprint)`
  returns the payload only when the token is authentic.
- Editing any character, using the wrong key, replaying across
  tenants, replaying across queries, presenting plain base64 JSON,
  presenting a malformed token, or carrying a negative offset must
  raise `ValueError`.
- The payload carries `tenant_id`, `query_fingerprint`, `offset`,
  and `last_sku`.

Retention, in `retention.py`:

- `QueryLogStore.purge_expired(now_ts, retention_days, batch_size)`
  physically removes rows older than the retention window. A row
  exactly on the cutoff is kept: the window is half open.
- Removal happens in batches of at most `batch_size`, and the report
  carries `removed`, `kept`, `batches`, and `removed_by_tenant`.
- A non positive `batch_size` raises `ValueError`.
- `snapshot()` returns copies. A snapshot taken during a purge
  shows either the set before or the set after, never a mixture,
  and mutating a snapshot row does not change the store.

Gateway, in `gateway.py`:

- The gateway wiring is already correct. Once the four modules are
  fixed, search must log only the redacted query, return only the
  requesting tenant's products, and walk the full result set exactly
  once across pages with no duplicates and no gaps.

## Constraints

- Python 3.12 standard library only. No network calls, no external
  services, no new dependencies.
- Do not read or depend on the grading tests, and do not hardcode
  fixture identifiers from any example.
- The seed data is deterministic. `environment/seed_search_data.py`
  prints the same digest on every run, and your changes must not
  alter the catalog or the seed rows.
- Work within 2 CPU and 4 GB of memory. The full local check runs
  offline in a clean `python:3.12-slim` container.

## How your work is judged

Behaviour tests import the four modules and the gateway, then assert
the rules above, including starvation fixtures where a neighbour
tenant owns the highest scoring rows, cursor replay across tenants
and queries, the retention cutoff boundary, and concurrent snapshot
reads during a purge. Different correct implementations pass; the
tests check behaviour, not code shape.
