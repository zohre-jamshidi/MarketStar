-- ============================================================
-- Raw Layer DDL
-- دادهٔ خام بدون تغییر، دقیقاً همان‌طور که از فایل آمده
-- ============================================================

CREATE SCHEMA IF NOT EXISTS raw;

-- مشتریان (خام)
CREATE TABLE IF NOT EXISTS raw.customers (
    customer_id    TEXT,
    segment        TEXT,
    region         TEXT
);

-- محصولات (خام)
CREATE TABLE IF NOT EXISTS raw.products (
    product_id     TEXT,
    category       TEXT,
    product_name   TEXT
);

-- واحدهای فروش (خام)
CREATE TABLE IF NOT EXISTS raw.stores (
    store_id       TEXT,
    channel        TEXT,
    region         TEXT
);

-- تغییرات مشتری (خام)
CREATE TABLE IF NOT EXISTS raw.customer_changes (
    customer_id    TEXT,
    segment        TEXT,
    effective_ts   TEXT
);

-- فروش حضوری (خام)
CREATE TABLE IF NOT EXISTS raw.pos_sales (
    line_id              TEXT,
    order_id             TEXT,
    order_ts             TEXT,
    customer_id          TEXT,
    product_id           TEXT,
    store_id             TEXT,
    quantity             TEXT,
    unit_price_minor     TEXT,
    unit_discount_minor  TEXT,
    unit_cost_minor      TEXT,
    source_file          TEXT,
    loaded_at            TIMESTAMPTZ DEFAULT NOW()
);

-- فروش آنلاین (خام)
CREATE TABLE IF NOT EXISTS raw.online_sales (
    line_id              TEXT,
    order_id             TEXT,
    order_ts             TEXT,
    customer_id          TEXT,
    product_id           TEXT,
    store_id             TEXT,
    quantity             TEXT,
    unit_price_minor     TEXT,
    unit_discount_minor  TEXT,
    unit_cost_minor      TEXT,
    source_file          TEXT,
    loaded_at            TIMESTAMPTZ DEFAULT NOW()
);

-- مرجوعی‌ها (خام)
CREATE TABLE IF NOT EXISTS raw.returns (
    return_id      TEXT,
    line_id        TEXT,
    return_ts      TEXT,
    quantity       TEXT,
    source_file    TEXT,
    loaded_at      TIMESTAMPTZ DEFAULT NOW()
);