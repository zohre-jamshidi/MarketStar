import argparse, psycopg2
DB = dict(host="localhost", port=5432, dbname="retail_oltp", user="retail_user", password="retail_pass")
def conn(): return psycopg2.connect(**DB)
def main(dbname):
    DB["dbname"] = dbname
    c = conn()
    try:
        with c.cursor() as cur:
            cur.execute("TRUNCATE dwh.fact_returns, dwh.fact_sales, dwh.dim_customer, dwh.dim_product, dwh.dim_store, dwh.dim_date RESTART IDENTITY CASCADE;")
            # dim_date
            cur.execute("""INSERT INTO dwh.dim_date
                SELECT (to_char(d,'YYYYMMDD'))::int, d, EXTRACT(DAY FROM d)::int, EXTRACT(MONTH FROM d)::int,
                       ((EXTRACT(MONTH FROM d)-1)/3+1)::int, EXTRACT(YEAR FROM d)::int,
                       EXTRACT(ISODOW FROM d)::int, EXTRACT(ISODOW FROM d) IN (6,7)
                FROM generate_series((SELECT MIN(order_ts::date)-60 FROM staging.sales),
                                     (SELECT MAX(order_ts::date)+60 FROM staging.sales), '1 day') d;""")
            # dim_customer SCD2
            cur.execute("""INSERT INTO dwh.dim_customer (customer_id, segment, region, valid_from, valid_to, is_current)
                SELECT c.customer_id, c.segment, c.region, '2025-01-01 00:00:00+00'::timestamptz,
                       COALESCE(ch.effective_ts, '9999-12-31 23:59:59+00'::timestamptz),
                       (ch.effective_ts IS NULL)
                FROM staging.customers c LEFT JOIN staging.customer_changes ch ON ch.customer_id = c.customer_id;""")
            cur.execute("""INSERT INTO dwh.dim_customer (customer_id, segment, region, valid_from, valid_to, is_current)
                SELECT c.customer_id, ch.segment, c.region, ch.effective_ts, '9999-12-31 23:59:59+00'::timestamptz, TRUE
                FROM staging.customer_changes ch JOIN staging.customers c ON c.customer_id = ch.customer_id;""")
            # dim_product, dim_store
            cur.execute("INSERT INTO dwh.dim_product (product_id, category, product_name) SELECT product_id, category, product_name FROM staging.products;")
            cur.execute("INSERT INTO dwh.dim_store (store_id, channel, region) SELECT store_id, channel, region FROM staging.stores;")
            # fact_sales
            cur.execute("""INSERT INTO dwh.fact_sales
                SELECT s.line_id, s.order_id, (to_char(s.order_ts,'YYYYMMDD'))::int,
                       dc.customer_sk, dp.product_sk, ds.store_sk, s.quantity,
                       s.unit_price_minor, s.unit_discount_minor, s.unit_cost_minor,
                       s.quantity*(s.unit_price_minor-s.unit_discount_minor),
                       s.quantity*s.unit_cost_minor, s.order_ts
                FROM staging.sales s
                JOIN dwh.dim_customer dc ON dc.customer_id = s.customer_id AND s.order_ts >= dc.valid_from AND s.order_ts < dc.valid_to
                JOIN dwh.dim_product dp ON dp.product_id = s.product_id
                JOIN dwh.dim_store ds ON ds.store_id = s.store_id;""")
            # fact_returns
            cur.execute("""INSERT INTO dwh.fact_returns
                SELECT r.return_id, r.line_id, (to_char(r.return_ts,'YYYYMMDD'))::int,
                       fs.customer_sk, fs.product_sk, fs.store_sk, r.quantity,
                       r.quantity*(fs.unit_price_minor-fs.unit_discount_minor),
                       r.quantity*fs.unit_cost_minor, r.return_ts
                FROM staging.returns r JOIN dwh.fact_sales fs ON fs.line_id = r.line_id;""")
        c.commit()
        with c.cursor() as cur:
            for t in ["dim_date","dim_customer","dim_product","dim_store","fact_sales","fact_returns"]:
                cur.execute(f"SELECT COUNT(*) FROM dwh.{t}")
                print(f"[OK] dwh.{t}: {cur.fetchone()[0]}")
    finally:
        c.close()
if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dbname", default="retail_oltp")
    args = parser.parse_args()
    main(args.dbname)