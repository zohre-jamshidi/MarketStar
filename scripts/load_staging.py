"""
load_staging.py
Raw -> Staging با اعتبارسنجی کامل
هر رکورد ردشده در staging.rejected_records با دلیل ثبت می‌شود.
"""
import argparse
import json
import psycopg2
from psycopg2.extras import execute_values

DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "dbname": "retail_oltp",
    "user": "retail_user",
    "password": "retail_pass",
}


def get_conn():
    return psycopg2.connect(**DB_CONFIG)


def truncate_staging(conn):
    with conn.cursor() as cur:
        cur.execute("""
            TRUNCATE staging.rejected_records,
                     staging.returns,
                     staging.sales,
                     staging.customer_changes,
                     staging.stores,
                     staging.products,
                     staging.customers
            RESTART IDENTITY;
        """)
    conn.commit()


def reject(cur, source_table, source_file, raw_data, reason):
    cur.execute("""
        INSERT INTO staging.rejected_records
            (source_table, source_file, raw_data, reject_reason)
        VALUES (%s, %s, %s, %s)
    """, (source_table, source_file, json.dumps(raw_data), reason))


def load_dimensions(conn):
    """ابعاد: customers, products, stores, customer_changes"""
    with conn.cursor() as cur:
        # customers
        cur.execute("""
            INSERT INTO staging.customers (customer_id, segment, region)
            SELECT customer_id, segment, region
            FROM raw.customers
            WHERE customer_id IS NOT NULL AND segment IS NOT NULL AND region IS NOT NULL
            ON CONFLICT (customer_id) DO NOTHING;
        """)

        # products
        cur.execute("""
            INSERT INTO staging.products (product_id, category, product_name)
            SELECT product_id, category, product_name
            FROM raw.products
            WHERE product_id IS NOT NULL AND category IS NOT NULL AND product_name IS NOT NULL
            ON CONFLICT (product_id) DO NOTHING;
        """)

        # stores
        cur.execute("""
            INSERT INTO staging.stores (store_id, channel, region)
            SELECT store_id, channel, region
            FROM raw.stores
            WHERE store_id IS NOT NULL AND channel IS NOT NULL AND region IS NOT NULL
            ON CONFLICT (store_id) DO NOTHING;
        """)

        # customer_changes (فقط اگر مشتری موجود باشد)
        cur.execute("""
            INSERT INTO staging.customer_changes (customer_id, segment, effective_ts)
            SELECT customer_id, segment, effective_ts::timestamptz
            FROM raw.customer_changes rc
            WHERE customer_id IS NOT NULL
              AND segment IS NOT NULL
              AND effective_ts IS NOT NULL
              AND EXISTS (SELECT 1 FROM staging.customers c WHERE c.customer_id = rc.customer_id);
        """)
    conn.commit()

    with conn.cursor() as cur:
        cur.execute("SELECT 'customers', COUNT(*) FROM staging.customers UNION ALL "
                    "SELECT 'products', COUNT(*) FROM staging.products UNION ALL "
                    "SELECT 'stores', COUNT(*) FROM staging.stores UNION ALL "
                    "SELECT 'customer_changes', COUNT(*) FROM staging.customer_changes")
        for name, cnt in cur.fetchall():
            print(f"[OK] staging.{name}: {cnt} rows")


def load_sales(conn, source_schema_table: str):
    """POS یا ONLINE از raw -> staging.sales با اعتبارسنجی"""
    with conn.cursor() as cur:
        # رکوردهای نامعتبر را جدا کن و در rejected ثبت کن
        cur.execute(f"""
            SELECT line_id, order_id, order_ts, customer_id, product_id, store_id,
                   quantity, unit_price_minor, unit_discount_minor, unit_cost_minor,
                   source_file
            FROM {source_schema_table}
            WHERE quantity::int <= 0
               OR customer_id NOT IN (SELECT customer_id FROM staging.customers)
               OR product_id NOT IN (SELECT product_id FROM staging.products)
               OR store_id NOT IN (SELECT store_id FROM staging.stores)
               OR order_ts IS NULL;
        """)
        bad_rows = cur.fetchall()
        for row in bad_rows:
            raw_dict = dict(zip(
                ["line_id", "order_id", "order_ts", "customer_id", "product_id",
                 "store_id", "quantity", "unit_price_minor", "unit_discount_minor",
                 "unit_cost_minor", "source_file"], row))
            # دلیل مشخص
            reasons = []
            if int(row[6]) <= 0:
                reasons.append("quantity <= 0")
            if row[3] not in [None] and row[3] is not None:
                pass
            reason = "invalid record"
            # تشخیص دقیق‌تر
            with conn.cursor() as c2:
                c2.execute("SELECT 1 FROM staging.customers WHERE customer_id = %s", (row[3],))
                if not c2.fetchone():
                    reason = "unknown customer"
                c2.execute("SELECT 1 FROM staging.products WHERE product_id = %s", (row[4],))
                if not c2.fetchone():
                    reason = "unknown product"
                c2.execute("SELECT 1 FROM staging.stores WHERE store_id = %s", (row[5],))
                if not c2.fetchone():
                    reason = "unknown store"
            if int(row[6]) <= 0:
                reason = "quantity <= 0"
            reject(cur, source_schema_table, row[10], raw_dict, reason)

        # رکوردهای معتبر
        cur.execute(f"""
            INSERT INTO staging.sales
                (line_id, order_id, order_ts, customer_id, product_id, store_id,
                 quantity, unit_price_minor, unit_discount_minor, unit_cost_minor, source_file)
            SELECT line_id, order_id, order_ts::timestamptz, customer_id, product_id, store_id,
                   quantity::int, unit_price_minor::bigint,
                   unit_discount_minor::bigint, unit_cost_minor::bigint, source_file
            FROM {source_schema_table}
            WHERE quantity::int > 0
              AND customer_id IN (SELECT customer_id FROM staging.customers)
              AND product_id IN (SELECT product_id FROM staging.products)
              AND store_id IN (SELECT store_id FROM staging.stores)
              AND order_ts IS NOT NULL
            ON CONFLICT (line_id) DO NOTHING;
        """)
    conn.commit()

    with conn.cursor() as cur:
        cur.execute(f"SELECT COUNT(*) FROM {source_schema_table}")
        total = cur.fetchone()[0]
    print(f"[OK] {source_schema_table}: {total} total, "
          f"{len(bad_rows)} rejected, {total - len(bad_rows)} loaded")


def load_returns(conn):
    """raw.returns -> staging.returns با اعتبارسنجی"""
    with conn.cursor() as cur:
        cur.execute("""
            SELECT return_id, line_id, return_ts, quantity, source_file
            FROM raw.returns
            WHERE quantity::int <= 0
               OR line_id NOT IN (SELECT line_id FROM staging.sales)
               OR return_ts IS NULL;
        """)
        bad = cur.fetchall()
        for row in bad:
            raw_dict = dict(zip(
                ["return_id", "line_id", "return_ts", "quantity", "source_file"], row))
            reason = "invalid return"
            if int(row[3]) <= 0:
                reason = "quantity <= 0"
            else:
                with conn.cursor() as c2:
                    c2.execute("SELECT 1 FROM staging.sales WHERE line_id = %s", (row[1],))
                    if not c2.fetchone():
                        reason = "unknown line_id"
            reject(cur, "raw.returns", row[4], raw_dict, reason)

        cur.execute("""
            INSERT INTO staging.returns (return_id, line_id, return_ts, quantity, source_file)
            SELECT return_id, line_id, return_ts::timestamptz, quantity::int, source_file
            FROM raw.returns
            WHERE quantity::int > 0
              AND line_id IN (SELECT line_id FROM staging.sales)
              AND return_ts IS NOT NULL
            ON CONFLICT (return_id) DO NOTHING;
        """)
    conn.commit()

    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM raw.returns")
        total = cur.fetchone()[0]
    print(f"[OK] raw.returns: {total} total, {len(bad)} rejected, {total - len(bad)} loaded")


def main():
    conn = get_conn()
    try:
        truncate_staging(conn)
        load_dimensions(conn)
        load_sales(conn, "raw.pos_sales")
        load_sales(conn, "raw.online_sales")
        load_returns(conn)

        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM staging.rejected_records")
            print(f"\n[SUMMARY] rejected_records: {cur.fetchone()[0]}")
    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dbname", default="retail_oltp")
    args = parser.parse_args()
    DB_CONFIG["dbname"] = args.dbname
    main()