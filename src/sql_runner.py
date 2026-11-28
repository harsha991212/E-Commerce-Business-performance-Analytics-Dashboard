"""
Loads the raw CSVs into a SQLite database and executes every tagged query
("-- name: <id>") in the sql/ folder, saving each result to
outputs/sql_results/<id>.csv.
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
DB_PATH = ROOT / "data" / "ecommerce.db"
SQL_DIR = ROOT / "sql"
RESULTS_DIR = ROOT / "outputs" / "sql_results"

TABLE_LOAD_ORDER = ["customers", "products", "orders", "order_items"]
NAME_TAG = re.compile(r"^--\s*name:\s*(\w+)\s*$", re.MULTILINE)


def build_database(db_path: Path = DB_PATH) -> sqlite3.Connection:
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript((SQL_DIR / "01_schema.sql").read_text(encoding="utf-8"))
    for table in TABLE_LOAD_ORDER:
        df = pd.read_csv(RAW_DIR / f"{table}.csv")
        cols = ", ".join(df.columns)
        placeholders = ", ".join("?" * len(df.columns))
        rows = df.astype(object).where(df.notna(), None).itertuples(index=False, name=None)
        con.executemany(f"INSERT INTO {table} ({cols}) VALUES ({placeholders})", rows)
    con.commit()
    return con


def parse_named_queries(sql_text: str) -> dict[str, str]:
    """Split a SQL file into {query_name: sql} using '-- name:' tags."""
    parts = NAME_TAG.split(sql_text)
    # parts = [preamble, name1, body1, name2, body2, ...]
    return {parts[i]: parts[i + 1].split(";")[0].strip() for i in range(1, len(parts), 2)}


def run_all_queries(con: sqlite3.Connection, out_dir: Path = RESULTS_DIR) -> dict[str, pd.DataFrame]:
    out_dir.mkdir(parents=True, exist_ok=True)
    results: dict[str, pd.DataFrame] = {}
    for sql_file in sorted(SQL_DIR.glob("0[2-9]_*.sql")):
        for name, query in parse_named_queries(sql_file.read_text(encoding="utf-8")).items():
            df = pd.read_sql_query(query, con)
            df.to_csv(out_dir / f"{name}.csv", index=False)
            results[name] = df
            print(f"  [{sql_file.name}] {name:<42} {len(df):>6,} rows")
    return results


def validate(con: sqlite3.Connection) -> None:
    """Basic data-quality checks; raises if anything is off."""
    checks = {
        "orphan order_items": "SELECT COUNT(*) FROM order_items oi LEFT JOIN orders o USING(order_id) WHERE o.order_id IS NULL",
        "orphan orders": "SELECT COUNT(*) FROM orders o LEFT JOIN customers c USING(customer_id) WHERE c.customer_id IS NULL",
        "orders without items": "SELECT COUNT(*) FROM orders o LEFT JOIN order_items oi USING(order_id) WHERE oi.order_id IS NULL",
        "negative prices": "SELECT COUNT(*) FROM order_items WHERE unit_price <= 0",
        "duplicate order ids": "SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM orders",
    }
    for label, q in checks.items():
        n = con.execute(q).fetchone()[0]
        status = "OK" if n == 0 else f"FAILED ({n})"
        print(f"  check: {label:<24} {status}")
        if n:
            raise ValueError(f"Data quality check failed: {label} = {n}")


if __name__ == "__main__":
    connection = build_database()
    validate(connection)
    run_all_queries(connection)
    connection.close()
