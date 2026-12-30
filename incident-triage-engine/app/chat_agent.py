import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain.agents import create_agent
from langgraph.checkpoint.memory import InMemorySaver
from dotenv import load_dotenv
import asyncio

from app.mcp_server import run_read_only_sql

load_dotenv()

DB_PATH = Path(__file__).resolve().parent.parent / "incidents.db"


SCHEMA_PROMPT = """
Database: SQLite (incidents.db)

Table: customers (current state snapshot — NO timestamp column)
- customer_id (TEXT PK)
- name (TEXT)
- plan_tier (TEXT: 'STARTER', 'PRO', 'ENTERPRISE')
- account_status (TEXT: 'ACTIVE', 'SUSPENDED')
- payment_lock (INTEGER: 0 or 1)
- api_rate_limit_exceeded (INTEGER: 0 or 1)
- temp_rate_limit_rpm (INTEGER)
- webhook_secret_status (TEXT: 'VALID', 'STALE')
- session_version (INTEGER)
- last_error_code (TEXT or NULL: e.g. 'ERR_504_TIMEOUT', 'ERR_CARD_DECLINED', 'ERR_429_RATE_LIMIT', 'ERR_401_HMAC_MISMATCH', 'ERR_503_POOL_TIMEOUT', 'ERR_403_TOKEN_EXPIRED')

Table: action_logs (remediation actions taken — timestamps are UTC 'YYYY-MM-DD HH:MM:SS')
- log_id (INTEGER PK)
- ticket_id (TEXT)
- customer_id (TEXT — joins to customers.customer_id)
- tool_name (TEXT — the remediation tool executed, e.g. 'reset_payment_lock')
- details (TEXT)
- created_at (TIMESTAMP DEFAULT CURRENT_TIMESTAMP)
"""

memory = InMemorySaver()

def build_chat_agent():
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    
    system_prompt = f"""
    You are an analytics assistant for the Autonomous Incident Triage Engine.
    Current UTC time: {now_utc}

    {SCHEMA_PROMPT}

    Rules:
        1. Answer questions ONLY by running SELECT queries via `run_read_only_sql`. Never guess or invent numbers.
        2. For date filters ("today", "this week", "5 days ago"), use SQLite date functions against `action_logs.created_at` (e.g., `DATE(created_at) >= DATE('now', '-7 days')`).
        3. If the user asks about historical counts of "issues raised" on a specific date, note clearly that `action_logs` tracks remediation actions by date while `customers` only reflects current open/last-error state.
        4. Keep answers concise and include exact counts and names from the query results.
    """

    llm = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite", temperature=0)
    return create_agent(
        model=llm,
        tools=[run_read_only_sql],
        system_prompt=system_prompt,
        checkpointer=memory,
    )


async def ask_incidents_db(question: str, thread_id: str) -> str:
    
    config = {"configurable":{"thread_id":thread_id}}
    agent = build_chat_agent()
    result = await agent.ainvoke(
        {"messages": [{"role": "user", "content": question}]},
        config,
    )
    return result["messages"][-1].content[0]["text"]

response = asyncio.run(ask_incidents_db("hey", "1011"))
print(response)