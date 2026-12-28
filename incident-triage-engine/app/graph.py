import os
import asyncio
from typing import TypedDict, Literal

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import START, END, StateGraph
from langgraph.types import interrupt

from app.mcp_server import (
    get_customer_status,
    grant_temp_rate_limit_boost,
    reset_payment_lock,
    revoke_stale_sessions,
    rotate_webhook_secret,
    scale_db_pool_recommendation,
    send_billing_update_link,
)
from app.retriever import HybridSearchRetriever
from app.schemas import TriageReport

load_dotenv()

# Initialize heavy components once at startup (not on every request!)
retriever = HybridSearchRetriever()
llm = ChatGoogleGenerativeAI(
    model="gemini-3.5-flash-lite",
    api_key=os.environ["GEMINI_API_KEY"],
    temperature=0
)
structured_llm = llm.with_structured_output(TriageReport)

class TriageState(TypedDict):
    ticket_id: str
    customer_id: str
    title: str
    description: str
    search_query: str
    db_record: dict
    runbooks: list[dict]
    retry_count: int
    needs_retry: bool
    report: dict
    execution_result: dict

# NODE 1
async def investigate_node(state: TriageState) -> dict:

    """Runs database lookup and hybrid runbook search IN PARALLEL."""

    db_task = asyncio.to_thread(get_customer_status, state["customer_id"])
    search_task = asyncio.to_thread(retriever.search, state["search_query"], 2)

    db_record, runbooks = await asyncio.gather(db_task, search_task)

    return {"db_record":db_record, "runbooks":runbooks}

# NODE 2
def critique_node(state: TriageState) -> dict:

    """
    Self-critique guardrail: if the top runbook score is weak (<= 0.0)
    and we haven't retried yet, enrich the query with the DB's last_error_code.
    """

    runbooks_top_score = state["runbooks"][0]["rerank_score"] if state["runbooks"] else -99.0
    db_error = state["db_record"].get("last_error_code")

    if runbooks_top_score <= 0.0 and db_error and state["retry_count"] < 1:
        refined_query = f"{state["title"]} {state["description"]} {db_error}"

        return {
            "search_query":refined_query,
            "retry_count": state["retry_count"] + 1,
            "needs_retry": True
        }
    
    return {"needs_retry":False}

# Conditional Edge
def route_after_critique(state: TriageState) -> Literal["investigate", "synthesize"]:

    """Conditional edge: loop back once or move forward to Gemini."""

    return "investigate" if state["needs_retry"] else "synthesize"

# NODE 3
def synthesize_node(state: TriageState) -> dict:

    """Calls Gemini with strict Pydantic output to generate the TriageReport."""

    runbook_context = "\n\n".join(
        f"--- {runbook["doc_id"]} (score={runbook["rerank_score"]}) --- \n{runbook["content"]}" for runbook in state["runbooks"]
    )

    prompt = f"""
        You are a senior Site Reliability Engineer triaging an incident ticket.
        Analyze ONLY the live database record and engineering runbooks below.
        Do NOT invent facts or cite documents not provided.

        Ticket ID: {state['ticket_id']}
        Customer ID: {state['customer_id']}
        Title: {state['title']}
        Description: {state['description']}

        Live Customer DB Record:
        {state['db_record']}

        Retrieved Engineering Runbooks:
        {runbook_context}

        Output a structured TriageReport with status="AWAITING_APPROVAL".
        """

    report_obj : TriageReport = structured_llm.invoke(prompt)

    return {"report":report_obj.model_dump()}

# NODE: 4
def approval_gate_node(state: TriageState) -> dict:

    """
    Pauses the workflow and waits for a human engineer to Approve or Reject.
    Nothing in the database is modified until Command(resume=...) arrives.
    """

    decision = interrupt({
        "message":"Execution Pause. Waiting for human approval before database fix...",
        "report":state["report"]
    })

    if not decision.get("approved"):
        updated_report = {**state["report"], "status":"REJECTED"}
        return {
            "report":updated_report,
            "execution_result":"Proposed fix rejected by human reviewer."
        }

    error_to_tool = {
        "ERR_504_TIMEOUT": reset_payment_lock,
        "ERR_CARD_DECLINED": send_billing_update_link,
        "ERR_429_RATE_LIMIT": grant_temp_rate_limit_boost,
        "ERR_401_HMAC_MISMATCH": rotate_webhook_secret,
        "ERR_503_POOL_TIMEOUT": scale_db_pool_recommendation,
        "ERR_403_TOKEN_EXPIRED": revoke_stale_sessions,
    }

    last_error = state["db_record"].get("last_error_code")
    tool_fn = error_to_tool.get(last_error)

    if tool_fn:
        exec_result = tool_fn(state["customer_id"], state["ticket_id"])
    else:
        exec_result = {
            "success": True,
            "action_taken": "No database write needed (account is healthy or unknown error).",
        }
    
    updated_report = {**state["report"], "status":"APPROVED"}
    return {"report":updated_report, "execution_result":exec_result}

# Graph
def build_triage_graph(use_checkpointer: bool = True):
    builder = StateGraph(TriageState)
    builder.add_node("investigate", investigate_node)
    builder.add_node("critique", critique_node)
    builder.add_node("synthesize", synthesize_node)
    builder.add_node("approval_gate", approval_gate_node)

    builder.add_edge(START, "investigate")
    builder.add_edge("investigate", "critique")
    builder.add_conditional_edges(
        "critique", 
        route_after_critique,
        {"investigate":"investigate", "synthesize":"synthesize"}
        )
    builder.add_edge("synthesize", "approval_gate")
    builder.add_edge("approval_gate", END)

    if use_checkpointer:
        checkpointer = MemorySaver()
        return builder.compile(checkpointer=checkpointer)
    return builder.compile()

# For FastAPI (WITH checkpointer — nothing else in your app needs to change)
triage_graph = build_triage_graph(use_checkpointer=True)

# For LangGraph Studio (NO checkpointer)
studio_graph = build_triage_graph(use_checkpointer=False)