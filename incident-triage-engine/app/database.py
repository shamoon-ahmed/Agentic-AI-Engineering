import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "incidents.db"


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Creates customers + action_logs tables and seeds 20 realistic rows."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS customers (
                customer_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                plan_tier TEXT NOT NULL,
                account_status TEXT NOT NULL,
                payment_lock INTEGER NOT NULL,
                api_rate_limit_exceeded INTEGER NOT NULL,
                temp_rate_limit_rpm INTEGER NOT NULL,
                webhook_secret_status TEXT NOT NULL,
                session_version INTEGER NOT NULL,
                last_error_code TEXT
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS action_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket_id TEXT NOT NULL,
                customer_id TEXT NOT NULL,
                tool_name TEXT NOT NULL,
                details TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        count = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        if count == 0:
            sample_customers = [
                # --- Payment Timeout (ERR_504_TIMEOUT) ---
                ("USR-4821", "Ayesha Khan", "PRO", "ACTIVE", 1, 0, 600, "VALID", 1, "ERR_504_TIMEOUT"),
                ("USR-4822", "Hamza Tariq", "STARTER", "ACTIVE", 1, 0, 60, "VALID", 1, "ERR_504_TIMEOUT"),
                ("USR-4823", "Zainab Raza", "ENTERPRISE", "ACTIVE", 1, 0, 2000, "VALID", 2, "ERR_504_TIMEOUT"),

                # --- Card Declined (ERR_CARD_DECLINED) ---
                ("USR-1099", "Bilal Ahmed", "ENTERPRISE", "SUSPENDED", 0, 0, 2000, "VALID", 1, "ERR_CARD_DECLINED"),
                ("USR-1100", "Hina Siddiqui", "PRO", "SUSPENDED", 0, 0, 600, "VALID", 1, "ERR_CARD_DECLINED"),
                ("USR-1101", "Usman Javed", "STARTER", "SUSPENDED", 0, 0, 60, "VALID", 1, "ERR_CARD_DECLINED"),

                # --- Rate Limit (ERR_429_RATE_LIMIT) ---
                ("USR-7734", "Sara Malik", "STARTER", "ACTIVE", 0, 1, 60, "VALID", 1, "ERR_429_RATE_LIMIT"),
                ("USR-7735", "Ali Hassan", "STARTER", "ACTIVE", 0, 1, 60, "VALID", 1, "ERR_429_RATE_LIMIT"),
                ("USR-7736", "Maha Noor", "PRO", "ACTIVE", 0, 1, 600, "VALID", 1, "ERR_429_RATE_LIMIT"),

                # --- Webhook HMAC Signature (ERR_401_HMAC_MISMATCH) ---
                ("USR-3010", "Faisal Mehmood", "PRO", "ACTIVE", 0, 0, 600, "STALE", 1, "ERR_401_HMAC_MISMATCH"),
                ("USR-3011", "Sana Qureshi", "ENTERPRISE", "ACTIVE", 0, 0, 2000, "STALE", 1, "ERR_401_HMAC_MISMATCH"),
                ("USR-3012", "Daniyal Shah", "STARTER", "ACTIVE", 0, 0, 60, "STALE", 1, "ERR_401_HMAC_MISMATCH"),

                # --- DB Connection Pool Exhaustion (ERR_503_POOL_TIMEOUT) ---
                ("USR-5501", "Kiran Fatima", "ENTERPRISE", "ACTIVE", 0, 0, 2000, "VALID", 1, "ERR_503_POOL_TIMEOUT"),
                ("USR-5502", "Taha Zuberi", "PRO", "ACTIVE", 0, 0, 600, "VALID", 1, "ERR_503_POOL_TIMEOUT"),

                # --- Session / Token Expiry (ERR_403_TOKEN_EXPIRED) ---
                ("USR-6201", "Amina Yousuf", "PRO", "ACTIVE", 0, 0, 600, "VALID", 1, "ERR_403_TOKEN_EXPIRED"),
                ("USR-6202", "Saad Anwar", "STARTER", "ACTIVE", 0, 0, 60, "VALID", 1, "ERR_403_TOKEN_EXPIRED"),
                ("USR-6203", "Nadia Kamran", "ENTERPRISE", "ACTIVE", 0, 0, 2000, "VALID", 3, "ERR_403_TOKEN_EXPIRED"),

                # --- Completely Healthy Control Accounts (False Alarms) ---
                ("USR-9001", "Omar Farooq", "PRO", "ACTIVE", 0, 0, 600, "VALID", 1, None),
                ("USR-9002", "Mariam Latif", "STARTER", "ACTIVE", 0, 0, 60, "VALID", 1, None),
                ("USR-9003", "Imran Sheikh", "ENTERPRISE", "ACTIVE", 0, 0, 2000, "VALID", 1, None),
            ]
            conn.executemany(
                """
                INSERT INTO customers (
                    customer_id, name, plan_tier, account_status,
                    payment_lock, api_rate_limit_exceeded, temp_rate_limit_rpm,
                    webhook_secret_status, session_version, last_error_code
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                sample_customers,
            )
            conn.commit()


if __name__ == "__main__":
    init_db()
    print(f"Database initialized with 20 customers at: {DB_PATH}")