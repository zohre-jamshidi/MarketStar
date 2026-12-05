-- ============================================================
-- Staging Layer DDL
-- دادهٔ پاک‌سازی‌شده + وضعیت و دلیل ردشدن هر رکورد
-- ============================================================

CREATE SCHEMA IF NOT EXISTS staging;

-- مشتریان (پاک‌سازی‌شده)
CREATE TABLE IF NOT EXISTS staging.customers (
    customer_id    TEXT PRIMARY KEY,
    segment        TEXT NOT NULL CHECK (segment IN ('REGULAR','LOYAL','NEW','VIP')),
    region         TEXT NOT NULL CHECK (region IN ('NORTH','SOUTH','EAST','WEST'))
);

-- محصولات (پاک‌سازی‌شده)
CREATE TABLE IF NOT EXISTS staging.products (
    product_id     TEXT PRIMARY KEY,
    category       TEXT NOT NULL CHECK (category IN ('HOME','SPORT','ELECTRONICS','APPAREL')),
    product_name   TEXT NOT NULL
);

-- واحدهای فروش (پاک‌سازی‌شده)
CREATE TABLE IF NOT EXISTS staging.stores (
    store_id       TEXT PRIMARY KEY,
    channel        TEXT NOT NULL CHECK (channel IN ('POS','ONLINE')),
    region         TEXT NOT NULL CHECK (region IN ('NORTH','SOUTH','EAST','WEST','ALL'))
);

-- تغییرات مشتری (پاک‌سازی‌شده)
CREATE TABLE IF NOT EXISTS staging.customer_changes (
    customer_id    TEXT NOT NULL REFERENCES staging.customers(customer_id),
    segment        TEXT NOT NULL,
    effective_ts   TIMESTAMPTZ NOT NULL
);

-- فروش (پاک‌سازی‌شده — POS + ONLINE در یک جدول)
CREATE TABLE IF NOT EXISTS staging.sales (
    line_id              TEXT PRIMARY KEY,
    order_id             TEXT NOT NULL,
    order_ts             TIMESTAMPTZ NOT NULL,
    customer_id          TEXT NOT NULL REFERENCES staging.customers(customer_id),
    product_id           TEXT NOT NULL REFERENCES staging.products(product_id),
    store_id             TEXT NOT NULL REFERENCES staging.stores(store_id),
    quantity             INTEGER NOT NULL CHECK (quantity > 0),
    unit_price_minor     BIGINT NOT NULL CHECK (unit_price_minor > 0),
    unit_discount_minor  BIGINT NOT NULL CHECK (unit_discount_minor >= 0),
    unit_cost_minor      BIGINT NOT NULL CHECK (unit_cost_minor > 0),
    source_file          TEXT NOT NULL,
    loaded_at            TIMESTAMPTZ DEFAULT NOW()
);

-- مرجوعی‌ها (پاک‌سازی‌شده)
CREATE TABLE IF NOT EXISTS staging.returns (
    return_id      TEXT PRIMARY KEY,
    line_id        TEXT NOT NULL REFERENCES staging.sales(line_id),
    return_ts      TIMESTAMPTZ NOT NULL,
    quantity       INTEGER NOT NULL CHECK (quantity > 0),
    source_file    TEXT NOT NULL,
    loaded_at      TIMESTAMPTZ DEFAULT NOW()
);

-- ردشده‌ها (Rejected Records) — هر رکوردی که وارد staging نشد
CREATE TABLE IF NOT EXISTS staging.rejected_records (
    reject_id      BIGSERIAL PRIMARY KEY,
    source_table   TEXT NOT NULL,       -- e.g. 'raw.pos_sales'
    source_file    TEXT,
    raw_data       JSONB NOT NULL,      -- خود رکورد خام
    reject_reason  TEXT NOT NULL,       -- e.g. 'negative quantity', 'unknown product', 'null customer'
    rejected_at    TIMESTAMPTZ DEFAULT NOW()
);

-- ایندکس‌های ضروری
CREATE INDEX IF NOT EXISTS idx_sales_order_ts      ON staging.sales (order_ts);
CREATE INDEX IF NOT EXISTS idx_sales_customer      ON staging.sales (customer_id);
CREATE INDEX IF NOT EXISTS idx_sales_product       ON staging.sales (product_id);
CREATE INDEX IF NOT EXISTS idx_sales_store         ON staging.sales (store_id);
CREATE INDEX IF NOT EXISTS idx_sales_order_id      ON staging.sales (order_id);
CREATE INDEX IF NOT EXISTS idx_returns_line_id     ON staging.returns (line_id);
CREATE INDEX IF NOT EXISTS idx_returns_return_ts   ON staging.returns (return_ts);