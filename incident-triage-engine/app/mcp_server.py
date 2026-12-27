import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mcp.server.mcpserver import MCPServer
from app.database import get_connection, init_db


# Ensure the SQLite database exists whenever the MCP server starts
init_db()

mcp = MCPServer("CustomerOpsToolbox")


@mcp.tool()
def get_customer_status(customer_id: str) -> dict:
    """
    [READ-ONLY] Look up a customer's live account status, payment lock state,
    rate limit flag, and last recorded error code in the production database.
    Safe to call automatically during incident investigation.
    """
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
        "last_error_code": row["last_error_code"],
        "api_rate_limit_exceeded": bool(row["api_rate_limit_exceeded"]),
    }


@mcp.tool()
def reset_payment_lock(customer_id: str, ticket_id: str) -> dict:
    """
    [WRITE ACTION - REQUIRES HUMAN APPROVAL] Clears a stuck payment_lock
    and resets last_error_code for a customer after a gateway timeout.
    """
    clean_id = customer_id.strip().upper()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT payment_lock FROM customers WHERE customer_id = ?",
            (clean_id,),
        ).fetchone()

        if not row:
            return {"success": False, "message": f"Customer {clean_id} not found."}

        if row["payment_lock"] == 0:
            return {
                "success": False,
                "message": f"Customer {clean_id} does not have an active payment lock.",
            }

        conn.execute(
            """
            UPDATE customers
            SET payment_lock = 0, last_error_code = NULL
            WHERE customer_id = ?
            """,
            (clean_id,),
        )
        conn.commit()

    return {
        "success": True,
        "customer_id": clean_id,
        "ticket_id": ticket_id,
        "action_taken": "Cleared payment_lock (1 -> 0) and cleared last_error_code",
    }


if __name__ == "__main__":
    # Runs the MCP server over standard input/output (stdio)
    mcp.run()