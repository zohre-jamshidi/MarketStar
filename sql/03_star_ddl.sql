CREATE SCHEMA IF NOT EXISTS dwh;

CREATE TABLE IF NOT EXISTS dwh.dim_date (
    date_key      INTEGER PRIMARY KEY,
    full_date     DATE NOT NULL UNIQUE,
    day           INTEGER NOT NULL,
    month         INTEGER NOT NULL,
    quarter       INTEGER NOT NULL,
    year          INTEGER NOT NULL,
    day_of_week   INTEGER NOT NULL,
    is_weekend    BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS dwh.dim_customer (
    customer_sk   BIGSERIAL PRIMARY KEY,
    customer_id   TEXT NOT NULL,
    segment       TEXT NOT NULL,
    region        TEXT NOT NULL,
    valid_from    TIMESTAMPTZ NOT NULL,
    valid_to      TIMESTAMPTZ,
    is_current    BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE (customer_id, valid_from)
);
CREATE INDEX IF NOT EXISTS idx_dim_customer_id ON dwh.dim_customer(customer_id);
CREATE INDEX IF NOT EXISTS idx_dim_customer_range ON dwh.dim_customer(customer_id, valid_from, valid_to);

CREATE TABLE IF NOT EXISTS dwh.dim_product (
    product_sk    BIGSERIAL PRIMARY KEY,
    product_id    TEXT NOT NULL UNIQUE,
    category      TEXT NOT NULL,
    product_name  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dwh.dim_store (
    store_sk      BIGSERIAL PRIMARY KEY,
    store_id      TEXT NOT NULL UNIQUE,
    channel       TEXT NOT NULL,
    region        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dwh.fact_sales (
    line_id              TEXT PRIMARY KEY,
    order_id             TEXT NOT NULL,
    date_key             INTEGER NOT NULL REFERENCES dwh.dim_date(date_key),
    customer_sk          BIGINT NOT NULL REFERENCES dwh.dim_customer(customer_sk),
    product_sk           BIGINT NOT NULL REFERENCES dwh.dim_product(product_sk),
    store_sk             BIGINT NOT NULL REFERENCES dwh.dim_store(store_sk),
    quantity             INTEGER NOT NULL,
    unit_price_minor     BIGINT NOT NULL,
    unit_discount_minor  BIGINT NOT NULL,
    unit_cost_minor      BIGINT NOT NULL,
    sales_after_discount BIGINT NOT NULL,
    sales_cost           BIGINT NOT NULL,
    order_ts             TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_fact_sales_date ON dwh.fact_sales(date_key);
CREATE INDEX IF NOT EXISTS idx_fact_sales_customer ON dwh.fact_sales(customer_sk);
CREATE INDEX IF NOT EXISTS idx_fact_sales_order ON dwh.fact_sales(order_id);

CREATE TABLE IF NOT EXISTS dwh.fact_returns (
    return_id            TEXT PRIMARY KEY,
    line_id              TEXT NOT NULL REFERENCES dwh.fact_sales(line_id),
    date_key             INTEGER NOT NULL REFERENCES dwh.dim_date(date_key),
    customer_sk          BIGINT NOT NULL REFERENCES dwh.dim_customer(customer_sk),
    product_sk           BIGINT NOT NULL REFERENCES dwh.dim_product(product_sk),
    store_sk             BIGINT NOT NULL REFERENCES dwh.dim_store(store_sk),
    quantity             INTEGER NOT NULL,
    refund_amount        BIGINT NOT NULL,
    returned_item_cost   BIGINT NOT NULL,
    return_ts            TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_fact_returns_date ON dwh.fact_returns(date_key);
CREATE INDEX IF NOT EXISTS idx_fact_returns_line ON dwh.fact_returns(line_id);