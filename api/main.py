"""
FastAPI — Endpoint تحلیلی + health + ۴ Query
"""
from datetime import date
from typing import Optional
import psycopg2
from psycopg2.extras import RealDictCursor
from fastapi import FastAPI, Query, HTTPException

DB = dict(host="localhost", port=5432, dbname="retail_oltp",
          user="retail_user", password="retail_pass")

app = FastAPI(title="Retail Analytics API", version="1.0")

def get_conn():
    return psycopg2.connect(**DB, cursor_factory=RealDictCursor)

def run_query(sql, params=None):
    c = get_conn()
    try:
        with c.cursor() as cur:
            cur.execute(sql, params or {})
            return cur.fetchall()
    finally:
        c.close()

# ---------- Health ----------
@app.get("/health")
def health():
    try:
        run_query("SELECT 1")
        return {"status": "ok", "db": "connected"}
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))

# ---------- Query 1: فروش خالص و سود هر کانال ----------
@app.get("/analytics/net_sales_by_channel")
def net_sales_by_channel(
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
):
    sql = """
        SELECT ds.channel,
               SUM(fs.sales_after_discount) AS gross_sales,
               COALESCE(SUM(fr.refund_amount), 0) AS refunds,
               SUM(fs.sales_after_discount) - COALESCE(SUM(fr.refund_amount), 0) AS net_sales,
               SUM(fs.sales_after_discount) - SUM(fs.sales_cost)
                 - (COALESCE(SUM(fr.refund_amount),0) - COALESCE(SUM(fr.returned_item_cost),0)) AS gross_profit
        FROM dwh.fact_sales fs
        JOIN dwh.dim_store ds ON ds.store_sk = fs.store_sk
        LEFT JOIN dwh.fact_returns fr ON fr.line_id = fs.line_id
        JOIN dwh.dim_date dd ON dd.date_key = fs.date_key
        WHERE (%(dfrom)s IS NULL OR dd.full_date >= %(dfrom)s)
          AND (%(dto)s   IS NULL OR dd.full_date <= %(dto)s)
        GROUP BY ds.channel
        ORDER BY ds.channel;
    """
    return run_query(sql, {"dfrom": date_from, "dto": date_to})

# ---------- Query 2: سود ناخالص هر دسته کالا ----------
@app.get("/analytics/gross_profit_by_category")
def gross_profit_by_category(
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
):
    sql = """
        SELECT dp.category,
               SUM(fs.sales_after_discount) AS gross_sales,
               COALESCE(SUM(fr.refund_amount), 0) AS refunds,
               SUM(fs.sales_after_discount) - COALESCE(SUM(fr.refund_amount), 0) AS net_sales,
               SUM(fs.sales_cost) - COALESCE(SUM(fr.returned_item_cost), 0) AS net_cost,
               (SUM(fs.sales_after_discount) - COALESCE(SUM(fr.refund_amount), 0))
               - (SUM(fs.sales_cost) - COALESCE(SUM(fr.returned_item_cost), 0)) AS gross_profit
        FROM dwh.fact_sales fs
        JOIN dwh.dim_product dp ON dp.product_sk = fs.product_sk
        LEFT JOIN dwh.fact_returns fr ON fr.line_id = fs.line_id
        JOIN dwh.dim_date dd ON dd.date_key = fs.date_key
        WHERE (%(dfrom)s IS NULL OR dd.full_date >= %(dfrom)s)
          AND (%(dto)s   IS NULL OR dd.full_date <= %(dto)s)
        GROUP BY dp.category
        ORDER BY gross_profit DESC;
    """
    return run_query(sql, {"dfrom": date_from, "dto": date_to})

# ---------- Query 3: نرخ مرجوعی هر گروه سفارش (بر اساس Batch) ----------
@app.get("/analytics/return_rate_by_batch")
def return_rate_by_batch():
    sql = """
        WITH sold AS (
            SELECT CASE
                     WHEN order_ts <  '2025-01-21' THEN 'Batch 1'
                     WHEN order_ts <  '2025-02-10' THEN 'Batch 2'
                     ELSE 'Batch 3'
                   END AS batch,
                   SUM(quantity) AS sold_units
            FROM dwh.fact_sales
            GROUP BY 1
        ),
        ret AS (
            SELECT CASE
                     WHEN fs.order_ts <  '2025-01-21' THEN 'Batch 1'
                     WHEN fs.order_ts <  '2025-02-10' THEN 'Batch 2'
                     ELSE 'Batch 3'
                   END AS batch,
                   SUM(fr.quantity) AS returned_units
            FROM dwh.fact_returns fr
            JOIN dwh.fact_sales fs ON fs.line_id = fr.line_id
            GROUP BY 1
        )
        SELECT s.batch, s.sold_units, COALESCE(r.returned_units, 0) AS returned_units,
               ROUND(100.0 * COALESCE(r.returned_units, 0) / s.sold_units, 4) AS return_rate_pct
        FROM sold s
        LEFT JOIN ret r USING (batch)
        ORDER BY s.batch;
    """
    return run_query(sql)

# ---------- Query 4: تعداد سفارش و مشتری یکتا ----------
@app.get("/analytics/distinct_counts")
def distinct_counts(
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
):
    sql = """
        SELECT COUNT(DISTINCT fs.order_id)      AS distinct_orders,
               COUNT(DISTINCT fs.customer_sk)   AS distinct_customers,
               COUNT(DISTINCT fs.line_id)       AS distinct_lines
        FROM dwh.fact_sales fs
        JOIN dwh.dim_date dd ON dd.date_key = fs.date_key
        WHERE (%(dfrom)s IS NULL OR dd.full_date >= %(dfrom)s)
          AND (%(dto)s   IS NULL OR dd.full_date <= %(dto)s);
    """
    return run_query(sql, {"dfrom": date_from, "dto": date_to})