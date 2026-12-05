"""
load_staging_fast.py — Staging با COPY (سریع)
"""
import argparse
import psycopg2

DB = dict(host="localhost", port=5432, dbname="retail_oltp",
          user="retail_user", password="retail_pass")

def conn(): return psycopg2.connect(**DB)

def main(dbname):
    DB["dbname"] = dbname
    c = conn()
    try:
        with c.cursor() as cur:
            cur.execute("TRUNCATE staging.rejected_records, staging.returns, staging.sales, staging.customer_changes, staging.stores, staging.products, staging.customers RESTART IDENTITY;")

            # ابعاد
            cur.execute("INSERT INTO staging.customers SELECT customer_id, segment, region FROM raw.customers WHERE customer_id IS NOT NULL;")
            cur.execute("INSERT INTO staging.products SELECT product_id, category, product_name FROM raw.products WHERE product_id IS NOT NULL;")
            cur.execute("INSERT INTO staging.stores SELECT store_id, channel, region FROM raw.stores WHERE store_id IS NOT NULL;")
            cur.execute("""INSERT INTO staging.customer_changes SELECT customer_id, segment, effective_ts::timestamptz FROM raw.customer_changes rc WHERE customer_id IN (SELECT customer_id FROM staging.customers);""")

            # sales (POS + ONLINE)
            for tbl in ("raw.pos_sales", "raw.online_sales"):
                cur.execute(f"""
                    INSERT INTO staging.sales
                    SELECT line_id, order_id, order_ts::timestamptz, customer_id, product_id, store_id,
                           quantity::int, unit_price_minor::bigint, unit_discount_minor::bigint,
                           unit_cost_minor::bigint, source_file
                    FROM {tbl}
                    WHERE quantity::int > 0
                      AND customer_id IN (SELECT customer_id FROM staging.customers)
                      AND product_id IN (SELECT product_id FROM staging.products)
                      AND store_id IN (SELECT store_id FROM staging.stores)
                      AND order_ts IS NOT NULL;
                """)

            # returns
            cur.execute("""
                INSERT INTO staging.returns
                SELECT return_id, line_id, return_ts::timestamptz, quantity::int, source_file
                FROM raw.returns
                WHERE quantity::int > 0
                  AND line_id IN (SELECT line_id FROM staging.sales)
                  AND return_ts IS NOT NULL;
            """)
        c.commit()

        with c.cursor() as cur:
            for t in ["customers", "products", "stores", "customer_changes", "sales", "returns"]:
                cur.execute(f"SELECT COUNT(*) FROM staging.{t}")
                print(f"[OK] staging.{t}: {cur.fetchone()[0]}")
            cur.execute("SELECT COUNT(*) FROM staging.rejected_records")
            print(f"[SUMMARY] rejected_records: {cur.fetchone()[0]}")
    finally:
        c.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dbname", default="retail_oltp")
    args = parser.parse_args()
    main(args.dbname)