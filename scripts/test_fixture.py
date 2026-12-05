"""
test_fixture.py
آزمون پذیرش: Fixture باید نتیجه دهد ۱ معتبر، ۱ تکراری، ۳ ردشده.
Fixture جداست و وارد گزارش اصلی نمی‌شود.
"""
import gzip
import json
from pathlib import Path
import psycopg2
from psycopg2.extras import execute_values

DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "dbname": "retail_oltp",
    "user": "retail_user",
    "password": "retail_pass",
}

FIXTURE_PATH = Path(r"G:\MarketStar\dev\quality_fixture.jsonl")


def get_conn():
    return psycopg2.connect(**DB_CONFIG)


def setup_fixture_table(conn):
    """یک جدول موقت برای Fixture می‌سازیم که با دادهٔ اصلی قاطی نشود"""
    with conn.cursor() as cur:
        cur.execute("CREATE SCHEMA IF NOT EXISTS fixture;")
        cur.execute("""
            DROP TABLE IF EXISTS fixture.sales_test;
            CREATE TABLE fixture.sales_test (
                line_id              TEXT PRIMARY KEY,
                order_id             TEXT,
                order_ts             TEXT,
                customer_id          TEXT,
                product_id           TEXT,
                store_id             TEXT,
                quantity             INTEGER,
                unit_price_minor     BIGINT,
                unit_discount_minor  BIGINT,
                unit_cost_minor      BIGINT,
                status               TEXT,   -- 'valid' | 'duplicate' | 'rejected'
                reject_reason        TEXT
            );
        """)
    conn.commit()


def process_fixture(conn):
    if not FIXTURE_PATH.exists():
        raise SystemExit(f"Fixture not found: {FIXTURE_PATH}")

    with open(FIXTURE_PATH, "r", encoding="utf-8") as f:
        records = [json.loads(line) for line in f if line.strip()]

    print(f"[INFO] Loaded {len(records)} fixture records")

    seen_line_ids = set()
    valid = 0
    duplicate = 0
    rejected = 0

    with conn.cursor() as cur:
        for rec in records:
            line_id = rec.get("line_id")
            reason = None
            status = None

            # ۱. تکراری؟
            if line_id in seen_line_ids:
                status = "duplicate"
                duplicate += 1
            else:
                # ۲. نامعتبر؟
                if rec.get("quantity") is None or int(rec["quantity"]) <= 0:
                    status, reason = "rejected", "quantity <= 0"
                    rejected += 1
                elif rec.get("product_id") == "UNKNOWN" or not rec.get("product_id"):
                    status, reason = "rejected", "unknown product"
                    rejected += 1
                elif not rec.get("customer_id"):
                    status, reason = "rejected", "null customer"
                    rejected += 1
                else:
                    status = "valid"
                    valid += 1

            seen_line_ids.add(line_id)
            cur.execute("""
                INSERT INTO fixture.sales_test
                    (line_id, order_id, order_ts, customer_id, product_id,
                     store_id, quantity, unit_price_minor, unit_discount_minor,
                     unit_cost_minor, status, reject_reason)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (line_id) DO NOTHING
            """, (
                rec.get("line_id"),
                rec.get("order_id"),
                rec.get("order_ts"),
                rec.get("customer_id"),
                rec.get("product_id"),
                rec.get("store_id"),
                rec.get("quantity"),
                rec.get("unit_price_minor"),
                rec.get("unit_discount_minor"),
                rec.get("unit_cost_minor"),
                status,
                reason,
            ))
    conn.commit()

    print(f"[RESULT] valid={valid}, duplicate={duplicate}, rejected={rejected}")
    return valid, duplicate, rejected


def main():
    conn = get_conn()
    try:
        setup_fixture_table(conn)
        valid, duplicate, rejected = process_fixture(conn)

        # آزمون پذیرش
        expected = (1, 1, 3)
        actual = (valid, duplicate, rejected)
        if actual == expected:
            print("\n✅ PASS: Fixture result matches acceptance test (1 valid, 1 duplicate, 3 rejected)")
        else:
            print(f"\n❌ FAIL: expected {expected}, got {actual}")
            raise SystemExit(1)

        # نمایش جزئیات
        with conn.cursor() as cur:
            cur.execute("SELECT line_id, status, reject_reason FROM fixture.sales_test ORDER BY line_id;")
            print("\n[ DETAIL ]")
            for row in cur.fetchall():
                print(f"  {row[0]:15s} | {row[1]:10s} | {row[2] or '-'}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()