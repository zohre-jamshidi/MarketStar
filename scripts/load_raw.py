"""
load_raw.py
بارگذاری داده‌های خام (CSV/JSONL) در schema.raw
بدون هیچ تبدیلی — داده دقیقاً همان‌طور که هست ذخیره می‌شود.
"""
import os
import gzip
import json
import argparse
from pathlib import Path
import pandas as pd
import psycopg2
from psycopg2.extras import execute_values

DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "dbname": "retail_oltp",
    "user": "retail_user",
    "password": "retail_pass",
}

RAW_DIR = Path(r"G:\MarketStar")


def get_conn():
    return psycopg2.connect(**DB_CONFIG)


def truncate_raw(conn):
    """پاک کردن raw برای اجرای مجدد (idempotent)"""
    with conn.cursor() as cur:
        cur.execute("""
            TRUNCATE raw.customers, raw.products, raw.stores,
                     raw.customer_changes, raw.pos_sales,
                     raw.online_sales, raw.returns
            RESTART IDENTITY;
        """)
    conn.commit()


def load_dimension_csv(conn, csv_path: Path, table: str, columns: list):
    """بارگذاری یک فایل CSV ابعادی در raw"""
    if not csv_path.exists():
        print(f"[SKIP] {csv_path} not found")
        return 0
    df = pd.read_csv(csv_path, dtype=str)
    rows = [tuple(row) for row in df[columns].itertuples(index=False)]
    with conn.cursor() as cur:
        execute_values(
            cur,
            f"INSERT INTO raw.{table} ({', '.join(columns)}) VALUES %s",
            rows,
        )
    conn.commit()
    print(f"[OK] raw.{table}: {len(rows)} rows")
    return len(rows)


def load_pos_batch(conn, gz_path: Path):
    """بارگذاری یک batch POS"""
    if not gz_path.exists():
        print(f"[SKIP] {gz_path} not found")
        return 0
    cols = ["line_id", "order_id", "order_ts", "customer_id", "product_id",
            "store_id", "quantity", "unit_price_minor",
            "unit_discount_minor", "unit_cost_minor"]
    df = pd.read_csv(gz_path, dtype=str)
    rows = [tuple(row) + (gz_path.name,) for row in df[cols].itertuples(index=False)]
    with conn.cursor() as cur:
        execute_values(
            cur,
            f"INSERT INTO raw.pos_sales ({', '.join(cols)}, source_file) VALUES %s",
            rows,
        )
    conn.commit()
    print(f"[OK] raw.pos_sales <- {gz_path.name}: {len(rows)} rows")
    return len(rows)


def load_online_batch(conn, gz_path: Path):
    """بارگذاری یک batch ONLINE (JSONL)"""
    if not gz_path.exists():
        print(f"[SKIP] {gz_path} not found")
        return 0
    cols = ["line_id", "order_id", "order_ts", "customer_id", "product_id",
            "store_id", "quantity", "unit_price_minor",
            "unit_discount_minor", "unit_cost_minor"]
    rows = []
    with gzip.open(gz_path, "rt", encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            rows.append(tuple(str(rec[c]) for c in cols) + (gz_path.name,))
    with conn.cursor() as cur:
        execute_values(
            cur,
            f"INSERT INTO raw.online_sales ({', '.join(cols)}, source_file) VALUES %s",
            rows,
        )
    conn.commit()
    print(f"[OK] raw.online_sales <- {gz_path.name}: {len(rows)} rows")
    return len(rows)


def load_returns_batch(conn, gz_path: Path):
    """بارگذاری یک batch مرجوعی"""
    if not gz_path.exists():
        print(f"[SKIP] {gz_path} not found")
        return 0
    cols = ["return_id", "line_id", "return_ts", "quantity"]
    df = pd.read_csv(gz_path, dtype=str)
    rows = [tuple(row) + (gz_path.name,) for row in df[cols].itertuples(index=False)]
    with conn.cursor() as cur:
        execute_values(
            cur,
            f"INSERT INTO raw.returns ({', '.join(cols)}, source_file) VALUES %s",
            rows,
        )
    conn.commit()
    print(f"[OK] raw.returns <- {gz_path.name}: {len(rows)} rows")
    return len(rows)


def main(dataset: str):
    base = RAW_DIR / dataset
    if not base.exists():
        raise SystemExit(f"Dataset folder not found: {base}")

    conn = get_conn()
    try:
        truncate_raw(conn)

        # ابعاد
        load_dimension_csv(conn, base / "customers.csv", "customers",
                           ["customer_id", "segment", "region"])
        load_dimension_csv(conn, base / "products.csv", "products",
                           ["product_id", "category", "product_name"])
        load_dimension_csv(conn, base / "stores.csv", "stores",
                           ["store_id", "channel", "region"])
        load_dimension_csv(conn, base / "customer_changes.csv", "customer_changes",
                           ["customer_id", "segment", "effective_ts"])

        # Batchها به ترتیب
        for b in ["01", "02", "03"]:
            load_pos_batch(conn, base / f"pos_batch_{b}.csv.gz")
            load_online_batch(conn, base / f"online_batch_{b}.jsonl.gz")
            load_returns_batch(conn, base / f"returns_batch_{b}.csv.gz")

        print("\n[DONE] raw layer loaded.")
    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", choices=["dev", "standard"])
    parser.add_argument("--dbname", default="retail_oltp")
    args = parser.parse_args()
    DB_CONFIG["dbname"] = args.dbname
    main(args.dataset)