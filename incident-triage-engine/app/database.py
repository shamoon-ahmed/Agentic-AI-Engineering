import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "incidents.db"


def get_connection() -> sqlite3.Connection:
    """Opens a SQLite connection that returns rows like Python dictionaries."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Creates the customers table and inserts 4 sample accounts if empty."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS customers (
                customer_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                plan_tier TEXT NOT NULL,
                account_status TEXT NOT NULL,
                payment_lock INTEGER NOT NULL,
                last_error_code TEXT,
                api_rate_limit_exceeded INTEGER NOT NULL
            )
            """
        )

        count = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        if count == 0:
            sample_customers = [
                # Scenario 1: Stuck payment lock after gateway timeout
                ("USR-4821", "Ayesha Khan", "PRO", "ACTIVE", 1, "ERR_504_TIMEOUT", 0),
                # Scenario 2: Account suspended due to expired card
                ("USR-1099", "Bilal Ahmed", "ENTERPRISE", "SUSPENDED", 0, "ERR_CARD_DECLINED", 0),
                # Scenario 3: Healthy account hitting API rate limits
                ("USR-7734", "Sara Malik", "STARTER", "ACTIVE", 0, "ERR_429_RATE_LIMIT", 1),
                # Scenario 4: Completely healthy account (no DB issue — false alarm!)
                ("USR-9001", "Omar Farooq", "PRO", "ACTIVE", 0, None, 0),
            ]
            conn.executemany(
                """
                INSERT INTO customers (
                    customer_id, name, plan_tier, account_status,
                    payment_lock, last_error_code, api_rate_limit_exceeded
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                sample_customers,
            )
            conn.commit()


if __name__ == "__main__":
    init_db()
    print(f"Database initialized at: {DB_PATH}")