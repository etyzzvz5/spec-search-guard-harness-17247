# Architecture and failure analysis

## Request path

A search request enters `SearchGateway.search` with a tenant id, the
raw query text, and a query vector. The gateway derives a query
fingerprint from tenant, normalised text, and category, decodes the
pagination cursor when one is presented, asks recall for one page
plus one lookahead row, mints the next cursor from the last row of
the page, and appends a redacted record to the query log store.
Each step delegates to a module with a single responsibility, which
is why the four defects can be repaired independently while their
interactions stay covered by gateway level tests.

## Why the defects are coupled

Redaction and relevance pull in opposite directions. Masking must
remove identifiers without deleting query terms, because the log
feeds relevance analysis; the suite therefore asserts both the
masked shapes and term survival, and a negative control that
destroys the whole query must fail.

Tenant isolation and recall quality pull in opposite directions.
Filtering a cross tenant ranking down to one tenant looks correct
on small fixtures and silently starves a tenant whose neighbours
score higher. The starvation fixture, with twenty neighbour rows
above every own row, separates pre scoring scoping from post
ranking filtering. The golden query set then proves that correct
scoping did not disturb relevance ordering on the seeded catalog:
twelve labelled queries keep their exact top five.

Cursor integrity and pagination completeness pull in opposite
directions. Signing the payload stops offset editing, and binding
tenant plus query fingerprint stops replay, but a fix that rejects
legitimate cursors would break page walks. The suite walks a
twelve row result set in pages of five and asserts every row
appears exactly once, alongside tamper, wrong key, cross tenant,
cross query, plain base64, malformed, and negative offset cases.

Retention and read consistency pull in opposite directions.
Deleting expired rows while searches append and snapshots are read
must never expose a half deleted set. The reference publishes the
kept rows by swapping one reference under a lock; the alternative
deletes in place under the same lock discipline. Both satisfy the
concurrent snapshot test, which observes only the before and after
sizes, and the seeded scale test, which purges the 4000 row log
fixture in batches of 250 and reconciles removed, kept, and per
tenant counts against an independently computed cutoff.

## Data and determinism

The catalog holds 900 products across three tenants with eight
dimension unit vectors, generated from seed 417247. The log fixture
holds 4000 rows aged across 120 days. Both derive from the seed
alone, so digests, golden rankings, and retention counts are
identical on every machine. No wall clock reading enters the
tests: the gateway clock is injectable and defaults to a fixed
timestamp, and retention takes its reference time as an argument.

## Deployment shape

The candidate image contains only the instruction, the task
declaration, and the environment tree. The verifier image mounts
the full tree and runs the same offline command. The optional
Postgres service shows the production mapping: a tenant first
index for scoped recall and an age index for batched retention
deletes, matching the in memory semantics the tests assert.
