import secrets
from mcp.server.mcpserver import MCPServer
from app.database import get_connection, init_db, DB_PATH
import sqlite3

init_db()

mcp = MCPServer("CustomerOpsToolbox")


def _log_action(conn, ticket_id: str, customer_id: str, tool_name: str, details: str) -> None:
    conn.execute(
        """
        INSERT INTO action_logs (ticket_id, customer_id, tool_name, details)
        VALUES (?, ?, ?, ?)
        """,
        (ticket_id, customer_id, tool_name, details),
    )


@mcp.tool()
def get_customer_status(customer_id: str) -> dict:
    """[READ-ONLY] Look up a customer's full live status across billing, API, webhook, and auth."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM customers WHERE customer_id = ?",
            (customer_id.strip().upper(),),
        ).fetchone()

    if not row:
        return {"found": False, "error": f"No customer found with ID {customer_id}"}

    return {
        "found": True,
        "customer_id": row["customer_id"],
        "name": row["name"],
        "plan_tier": row["plan_tier"],
        "account_status": row["account_status"],
        "payment_lock": bool(row["payment_lock"]),
        "api_rate_limit_exceeded": bool(row["api_rate_limit_exceeded"]),
        "temp_rate_limit_rpm": row["temp_rate_limit_rpm"],
        "webhook_secret_status": row["webhook_secret_status"],
        "session_version": row["session_version"],
        "last_error_code": row["last_error_code"],
    }


@mcp.tool()
def reset_payment_lock(customer_id: str, ticket_id: str) -> dict:
    """[WRITE - APPROVAL REQUIRED] Clears stuck payment_lock after ERR_504_TIMEOUT."""
    cid = customer_id.strip().upper()
    with get_connection() as conn:
        conn.execute(
            "UPDATE customers SET payment_lock = 0, last_error_code = NULL WHERE customer_id = ?",
            (cid,),
        )
        msg = "Cleared payment_lock (1 -> 0) and last_error_code"
        _log_action(conn, ticket_id, cid, "reset_payment_lock", msg)
        conn.commit()
    return {"success": True, "tool": "reset_payment_lock", "action_taken": msg}


@mcp.tool()
def send_billing_update_link(customer_id: str, ticket_id: str) -> dict:
    """[WRITE - APPROVAL REQUIRED] Queues a billing-method update email after ERR_CARD_DECLINED."""
    cid = customer_id.strip().upper()
    with get_connection() as conn:
        msg = "Queued billing update email (account stays SUSPENDED until card is updated)"
        _log_action(conn, ticket_id, cid, "send_billing_update_link", msg)
        conn.commit()
    return {"success": True, "tool": "send_billing_update_link", "action_taken": msg}


@mcp.tool()
def grant_temp_rate_limit_boost(customer_id: str, ticket_id: str) -> dict:
    """[WRITE - APPROVAL REQUIRED] Clears rate limit flag and grants temporary +60 RPM boost."""
    cid = customer_id.strip().upper()
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE customers
            SET api_rate_limit_exceeded = 0,
                temp_rate_limit_rpm = temp_rate_limit_rpm + 60,
                last_error_code = NULL
            WHERE customer_id = ?
            """,
            (cid,),
        )
        msg = "Cleared api_rate_limit_exceeded and granted +60 RPM temporary burst boost"
        _log_action(conn, ticket_id, cid, "grant_temp_rate_limit_boost", msg)
        conn.commit()
    return {"success": True, "tool": "grant_temp_rate_limit_boost", "action_taken": msg}


@mcp.tool()
def rotate_webhook_secret(customer_id: str, ticket_id: str) -> dict:
    """[WRITE - APPROVAL REQUIRED] Rotates signing secret after ERR_401_HMAC_MISMATCH."""
    cid = customer_id.strip().upper()
    preview_secret = f"whsec_{secrets.token_hex(4)}... (masked)"
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE customers
            SET webhook_secret_status = 'ROTATED', last_error_code = NULL
            WHERE customer_id = ?
            """,
            (cid,),
        )
        msg = f"Rotated webhook secret ({preview_secret}) and cleared ERR_401_HMAC_MISMATCH"
        _log_action(conn, ticket_id, cid, "rotate_webhook_secret", msg)
        conn.commit()
    return {"success": True, "tool": "rotate_webhook_secret", "action_taken": msg}


@mcp.tool()
def scale_db_pool_recommendation(customer_id: str, ticket_id: str) -> dict:
    """[WRITE - APPROVAL REQUIRED] Files an infra task to scale PgBouncer pool on ERR_503_POOL_TIMEOUT."""
    cid = customer_id.strip().upper()
    with get_connection() as conn:
        msg = "Created SRE infra alert: terminate idle queries >60s & scale PgBouncer pool 50 -> 100"
        _log_action(conn, ticket_id, cid, "scale_db_pool_recommendation", msg)
        conn.commit()
    return {"success": True, "tool": "scale_db_pool_recommendation", "action_taken": msg}


@mcp.tool()
def revoke_stale_sessions(customer_id: str, ticket_id: str) -> dict:
    """[WRITE - APPROVAL REQUIRED] Increments session_version to invalidate expired JWTs."""
    cid = customer_id.strip().upper()
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE customers
            SET session_version = session_version + 1, last_error_code = NULL
            WHERE customer_id = ?
            """,
            (cid,),
        )
        msg = "Incremented session_version to revoke stale auth tokens"
        _log_action(conn, ticket_id, cid, "revoke_stale_sessions", msg)
        conn.commit()
    return {"success": True, "tool": "revoke_stale_sessions", "action_taken": msg}

@mcp.tool()
def run_read_only_sql(query: str) -> str:
    """Executes a read-only SELECT SQLite query against incidents.db and returns the rows."""
    cleaned = query.strip().lstrip(";").upper()
    if not (cleaned.startswith("SELECT") or cleaned.startswith("WITH")):
        return "Error: Only SELECT or WITH queries are allowed."
    try:
        with sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.execute(query)
            rows = [dict(row) for row in cur.fetchmany(50)]
        return str(rows) if rows else "Query returned 0 rows."
    except Exception as e:
        return f"SQL Error: {e}"

if __name__ == "__main__":
    mcp.run()