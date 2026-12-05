"""
load_star.py — Staging -> Star Schema با SCD2
"""
import psycopg2
from psycopg2.extras import execute_values
from datetime import datetime, date, timedelta

DB = dict(host="localhost", port=5432, dbname="retail_oltp",
          user="retail_user", password="retail_pass")

def conn(): return psycopg2.connect(**DB)

def load_dim_date(c):
    with c.cursor() as cur:
        cur.execute("SELECT MIN(order_ts::date), MAX(order_ts::date) FROM staging.sales")
        dmin, dmax = cur.fetchone()
        # بازه را کمی بزرگ‌تر بگیر (۶۰ روز قبل و بعد)
        start = dmin - timedelta(days=60)
        end = dmax + timedelta(days=60)
        rows = []
        d = start
        while d <= end:
            dk = int(d.strftime("%Y%m%d"))
            rows.append((dk, d, d.day, d.month, (d.month-1)//3+1, d.year,
                         d.isoweekday(), d.isoweekday() in (6,7)))
            d += timedelta(days=1)
        execute_values(cur,
            "INSERT INTO dwh.dim_date VALUES %s ON CONFLICT (date_key) DO NOTHING", rows)
    c.commit()
    print(f"[OK] dim_date: {len(rows)} days")

def load_dim_customer_scd2(c):
    """SCD2: نسخه اول از customers، نسخه دوم از customer_changes"""
    with c.cursor() as cur:
        # نسخه ۱: از ابتدای زمان تا اولین تغییر
        cur.execute("""
            INSERT INTO dwh.dim_customer
                (customer_id, segment, region, valid_from, valid_to, is_current)
            SELECT c.customer_id, c.segment, c.region,
                   '2025-01-01 00:00:00+00'::timestamptz,
                   COALESCE(ch.effective_ts, '9999-12-31 23:59:59+00'::timestamptz),
                   (ch.effective_ts IS NULL)
            FROM staging.customers c
            LEFT JOIN staging.customer_changes ch ON ch.customer_id = c.customer_id
            ON CONFLICT (customer_id, valid_from) DO NOTHING;
        """)
        # نسخه ۲: از effective_ts تا بی‌نهایت
        cur.execute("""
            INSERT INTO dwh.dim_customer
                (customer_id, segment, region, valid_from, valid_to, is_current)
            SELECT c.customer_id, ch.segment, c.region,
                   ch.effective_ts, '9999-12-31 23:59:59+00'::timestamptz, TRUE
            FROM staging.customer_changes ch
            JOIN staging.customers c ON c.customer_id = ch.customer_id
            ON CONFLICT (customer_id, valid_from) DO NOTHING;
        """)
    c.commit()
    with c.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM dwh.dim_customer")
        print(f"[OK] dim_customer: {cur.fetchone()[0]} versions")

def load_dim_product(c):
    with c.cursor() as cur:
        cur.execute("""
            INSERT INTO dwh.dim_product (product_id, category, product_name)
            SELECT product_id, category, product_name FROM staging.products
            ON CONFLICT (product_id) DO NOTHING;
        """)
    c.commit()
    print("[OK] dim_product")

def load_dim_store(c):
    with c.cursor() as cur:
        cur.execute("""
            INSERT INTO dwh.dim_store (store_id, channel, region)
            SELECT store_id, channel, region FROM staging.stores
            ON CONFLICT (store_id) DO NOTHING;
        """)
    c.commit()
    print("[OK] dim_store")

def load_fact_sales(c):
    with c.cursor() as cur:
        cur.execute("""
            INSERT INTO dwh.fact_sales
                (line_id, order_id, date_key, customer_sk, product_sk, store_sk,
                 quantity, unit_price_minor, unit_discount_minor, unit_cost_minor,
                 sales_after_discount, sales_cost, order_ts)
            SELECT s.line_id, s.order_id,
                   CAST(to_char(s.order_ts, 'YYYYMMDD') AS INTEGER),
                   dc.customer_sk, dp.product_sk, ds.store_sk,
                   s.quantity, s.unit_price_minor, s.unit_discount_minor, s.unit_cost_minor,
                   s.quantity * (s.unit_price_minor - s.unit_discount_minor),
                   s.quantity * s.unit_cost_minor,
                   s.order_ts
            FROM staging.sales s
            JOIN dwh.dim_customer dc
              ON dc.customer_id = s.customer_id
             AND s.order_ts >= dc.valid_from
             AND s.order_ts <  dc.valid_to
            JOIN dwh.dim_product dp ON dp.product_id = s.product_id
            JOIN dwh.dim_store ds ON ds.store_id = s.store_id
            ON CONFLICT (line_id) DO NOTHING;
        """)
    c.commit()
    with c.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM dwh.fact_sales")
        print(f"[OK] fact_sales: {cur.fetchone()[0]}")

def load_fact_returns(c):
    """مرجوعی -> customer_sk نسخه‌ای که در زمان فروش اصلی فعال بوده"""
    with c.cursor() as cur:
        cur.execute("""
            INSERT INTO dwh.fact_returns
                (return_id, line_id, date_key, customer_sk, product_sk, store_sk,
                 quantity, refund_amount, returned_item_cost, return_ts)
            SELECT r.return_id, r.line_id,
                   CAST(to_char(r.return_ts, 'YYYYMMDD') AS INTEGER),
                   fs.customer_sk, fs.product_sk, fs.store_sk,
                   r.quantity,
                   r.quantity * (fs.unit_price_minor - fs.unit_discount_minor),
                   r.quantity * fs.unit_cost_minor,
                   r.return_ts
            FROM staging.returns r
            JOIN dwh.fact_sales fs ON fs.line_id = r.line_id
            ON CONFLICT (return_id) DO NOTHING;
        """)
    c.commit()
    with c.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM dwh.fact_returns")
        print(f"[OK] fact_returns: {cur.fetchone()[0]}")

def main():
    c = conn()
    try:
        # idempotent: خالی کردن DWH
        with c.cursor() as cur:
            cur.execute("""
                TRUNCATE dwh.fact_returns, dwh.fact_sales,
                         dwh.dim_customer, dwh.dim_product,
                         dwh.dim_store, dwh.dim_date RESTART IDENTITY CASCADE;
            """)
        c.commit()
        load_dim_date(c)
        load_dim_customer_scd2(c)
        load_dim_product(c)
        load_dim_store(c)
        load_fact_sales(c)
        load_fact_returns(c)
        print("\n[DONE] Star Schema loaded.")
    finally:
        c.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dbname", default="retail_oltp")
    args = parser.parse_args()
    DB_CONFIG["dbname"] = args.dbname
    main()