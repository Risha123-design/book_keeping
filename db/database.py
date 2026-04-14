import json
import sqlite3


def _build_range_clause(range_key: str) -> str:
    clauses = {
        "today": "date(created_at) = date('now', 'localtime')",
        "yesterday": "date(created_at) = date('now', 'localtime', '-1 day')",
        "last_7_days": "datetime(created_at) >= datetime('now', 'localtime', '-7 days')",
        "this_week": "date(created_at) >= date('now', 'localtime', '-' || ((cast(strftime('%w', 'now', 'localtime') as integer) + 6) % 7) || ' days') AND date(created_at) <= date('now', 'localtime')",
        "last_week": "date(created_at) >= date('now', 'localtime', '-' || (((cast(strftime('%w', 'now', 'localtime') as integer) + 6) % 7) + 7) || ' days') AND date(created_at) < date('now', 'localtime', '-' || ((cast(strftime('%w', 'now', 'localtime') as integer) + 6) % 7) || ' days')",
        "this_month": "strftime('%Y-%m', created_at) = strftime('%Y-%m', 'now', 'localtime')",
        "last_month": "strftime('%Y-%m', created_at) = strftime('%Y-%m', 'now', 'localtime', '-1 month')",
    }
    return clauses.get(range_key, clauses["last_7_days"])

def init_db():
    conn = sqlite3.connect("bookkeeping.db")
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            farmer_id TEXT,
            type TEXT,
            category TEXT,
            amount REAL,
            quantity REAL,
            unit TEXT,
            price_per_unit REAL,
            price_unit TEXT,
            text TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS pending_confirmations (
            id TEXT PRIMARY KEY,
            farmer_id TEXT NOT NULL,
            type TEXT NOT NULL,
            category TEXT NOT NULL,
            amount REAL NOT NULL,
            text TEXT NOT NULL,
            records_json TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cur.execute("PRAGMA table_info(pending_confirmations)")
    columns = {row[1] for row in cur.fetchall()}
    if "records_json" not in columns:
        cur.execute("ALTER TABLE pending_confirmations ADD COLUMN records_json TEXT")

    cur.execute("PRAGMA table_info(records)")
    record_columns = {row[1] for row in cur.fetchall()}
    if "quantity" not in record_columns:
        cur.execute("ALTER TABLE records ADD COLUMN quantity REAL")
    if "unit" not in record_columns:
        cur.execute("ALTER TABLE records ADD COLUMN unit TEXT")
    if "price_per_unit" not in record_columns:
        cur.execute("ALTER TABLE records ADD COLUMN price_per_unit REAL")
    if "price_unit" not in record_columns:
        cur.execute("ALTER TABLE records ADD COLUMN price_unit TEXT")

    conn.commit()
    conn.close()


def save_record(farmer_id: str, record: dict):
    conn = sqlite3.connect("bookkeeping.db")
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO records (farmer_id, type, category, amount, quantity, unit, price_per_unit, price_unit, text)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        farmer_id,
        record["type"],
        record["category"],
        record["amount"],
        record.get("quantity"),
        record.get("unit"),
        record.get("price_per_unit"),
        record.get("price_unit"),
        record["text"]
    ))

    conn.commit()
    conn.close()


def save_pending_confirmation(confirm_id: str, farmer_id: str, records: list[dict], text: str):
    conn = sqlite3.connect("bookkeeping.db")
    cur = conn.cursor()
    first_record = records[0]

    cur.execute("""
        INSERT OR REPLACE INTO pending_confirmations (id, farmer_id, type, category, amount, text, records_json)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        confirm_id,
        farmer_id,
        first_record["type"],
        first_record["category"],
        first_record["amount"],
        text,
        json.dumps(records),
    ))

    conn.commit()
    conn.close()


def get_latest_pending_confirmation(farmer_id: str):
    conn = sqlite3.connect("bookkeeping.db")
    cur = conn.cursor()

    cur.execute("""
        SELECT id, farmer_id, type, category, amount, text, records_json, created_at
        FROM pending_confirmations
        WHERE farmer_id = ?
        ORDER BY created_at DESC
        LIMIT 1
    """, (farmer_id,))

    row = cur.fetchone()
    conn.close()

    if not row:
        return None

    if row[6]:
        records = json.loads(row[6])
    else:
        records = [{
            "type": row[2],
            "category": row[3],
            "amount": row[4],
            "text": row[5],
        }]

    return {
        "confirm_id": row[0],
        "farmer_id": row[1],
        "record": records[0],
        "records": records,
        "created_at": row[7],
    }


def delete_pending_confirmation(confirm_id: str):
    conn = sqlite3.connect("bookkeeping.db")
    cur = conn.cursor()

    cur.execute("DELETE FROM pending_confirmations WHERE id = ?", (confirm_id,))

    conn.commit()
    conn.close()


def get_recent_records(farmer_id: str, limit: int = 5) -> list[dict]:
    conn = sqlite3.connect("bookkeeping.db")
    cur = conn.cursor()

    cur.execute("""
        SELECT type, category, amount, quantity, unit, price_per_unit, price_unit, text, created_at
        FROM records
        WHERE farmer_id = ?
        ORDER BY created_at DESC, id DESC
        LIMIT ?
    """, (farmer_id, limit))

    rows = cur.fetchall()
    conn.close()

    return [
        {
            "type": row[0],
            "category": row[1],
            "amount": row[2],
            "quantity": row[3],
            "unit": row[4],
            "price_per_unit": row[5],
            "price_unit": row[6],
            "text": row[7],
            "created_at": row[8],
        }
        for row in rows
    ]


def get_weekly_totals(farmer_id: str) -> dict:
    return get_totals_for_range(farmer_id, "last_7_days")


def get_totals_for_range(farmer_id: str, range_key: str) -> dict:
    conn = sqlite3.connect("bookkeeping.db")
    cur = conn.cursor()
    range_clause = _build_range_clause(range_key)

    cur.execute(f"""
        SELECT
            COALESCE(SUM(CASE WHEN type = 'expense' THEN amount ELSE 0 END), 0),
            COALESCE(SUM(CASE WHEN type = 'income' THEN amount ELSE 0 END), 0),
            COALESCE(SUM(CASE WHEN type = 'yield' THEN amount ELSE 0 END), 0),
            COUNT(*)
        FROM records
        WHERE farmer_id = ?
          AND {range_clause}
    """, (farmer_id,))

    row = cur.fetchone()
    conn.close()

    expense_total, income_total, yield_total, record_count = row
    return {
        "expense_total": expense_total,
        "income_total": income_total,
        "yield_total": yield_total,
        "record_count": record_count,
        "net_total": income_total - expense_total,
    }


def get_weekly_category_totals(farmer_id: str, record_type: str = "expense", limit: int = 5) -> list[dict]:
    return get_category_totals_for_range(farmer_id, "last_7_days", record_type, limit)


def get_category_totals_for_range(
    farmer_id: str,
    range_key: str,
    record_type: str = "expense",
    limit: int = 5,
) -> list[dict]:
    conn = sqlite3.connect("bookkeeping.db")
    cur = conn.cursor()
    range_clause = _build_range_clause(range_key)

    cur.execute(f"""
        SELECT category, COALESCE(SUM(amount), 0) AS total_amount, COUNT(*)
        FROM records
        WHERE farmer_id = ?
          AND type = ?
          AND {range_clause}
        GROUP BY category
        HAVING total_amount > 0
        ORDER BY total_amount DESC, category ASC
        LIMIT ?
    """, (farmer_id, record_type, limit))

    rows = cur.fetchall()
    conn.close()

    return [
        {
            "category": row[0],
            "total_amount": row[1],
            "count": row[2],
        }
        for row in rows
    ]


def delete_zero_amount_other_records(farmer_id: str) -> int:
    conn = sqlite3.connect("bookkeeping.db")
    cur = conn.cursor()

    cur.execute("""
        DELETE FROM records
        WHERE farmer_id = ?
          AND category = 'other'
          AND amount = 0
          AND LOWER(TRIM(text)) IN ('ok', 'okay', 'hi', 'hello', 'thanks', 'thank you')
    """, (farmer_id,))

    deleted_count = cur.rowcount
    conn.commit()
    conn.close()
    return deleted_count









