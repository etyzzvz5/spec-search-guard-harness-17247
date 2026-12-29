-- Reference schema for the containerised variant of the task.
-- The offline verifier uses the in memory store; this schema shows
-- how the same rules map onto Postgres in a deployed gateway.

CREATE TABLE IF NOT EXISTS products (
    tenant_id   TEXT NOT NULL,
    sku         TEXT NOT NULL,
    title       TEXT NOT NULL,
    category    TEXT NOT NULL,
    embedding   REAL[] NOT NULL,
    stock       INTEGER NOT NULL DEFAULT 0,
    updated_at  BIGINT NOT NULL,
    PRIMARY KEY (tenant_id, sku)
);

-- Tenant first in the index so recall can scope candidates before
-- ranking instead of filtering a cross tenant page afterwards.
CREATE INDEX IF NOT EXISTS products_tenant_category_idx
    ON products (tenant_id, category, sku);

CREATE TABLE IF NOT EXISTS query_logs (
    id           BIGSERIAL PRIMARY KEY,
    tenant_id    TEXT NOT NULL,
    query_text   TEXT NOT NULL,
    category     TEXT NOT NULL DEFAULT '',
    result_count INTEGER NOT NULL DEFAULT 0,
    ts           BIGINT NOT NULL
);

-- Retention deletes in bounded batches by age. The index keeps each
-- batch cheap and the cutoff comparison stays a half open range.
CREATE INDEX IF NOT EXISTS query_logs_ts_idx
    ON query_logs (ts, tenant_id);

-- Example retention batch, repeated until it deletes zero rows:
-- DELETE FROM query_logs
-- WHERE id IN (SELECT id FROM query_logs WHERE ts < $1 LIMIT 500);
