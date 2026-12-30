from fastapi import FastAPI
from app.schemas import TriageReport, TicketInput, ApprovalDecision, ChatRequest, ChatResponse
from app.graph import triage_graph
from langgraph.types import Command
from app.chat_agent import ask_incidents_db
from fastapi import HTTPException
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(
    title="Autonomous Incident Triage Engine",
    version="0.1.0"
)

@app.get("/health")
async def health_check() -> dict[str, str]:
    return {"status":"healthy"}

@app.post("/webhooks/ticket")
async def receive_ticket(ticket: TicketInput) -> dict:

    """Starts the LangGraph investigation and pauses at the human approval gate."""

    config = {"configurable":{"thread_id":ticket.ticket_id}}

    initial_state = {
        "ticket_id": ticket.ticket_id,
        "customer_id": ticket.customer_id,
        "title": ticket.title,
        "description": ticket.description,
        "search_query": f"{ticket.title} {ticket.description}",
        "db_record": {},
        "runbooks": [],
        "retry_count": 0,
        "needs_retry": False,
        "report": {},
        "execution_result": {} 
    }

    result = await triage_graph.ainvoke(initial_state, config=config)

    return {
        "ticket_id":ticket.ticket_id,
        "status":"AWAITING_APPROVAL",
        "report":result["report"]
    }

@app.post("/webhooks/ticket/{ticket_id}/decide")
async def decide_ticket(ticket_id: str, decision: ApprovalDecision) -> dict:

    """Resumes the paused LangGraph thread with the human engineer's decision."""

    config = {"configurable":{"thread_id":ticket_id}}

    result = await triage_graph.ainvoke(
        Command(resume={"approved":decision.approved, "notes":decision.reviewer_note}),
        config=config
    )

    return {
        "ticket_id":ticket_id,
        "status":result["report"]["status"],
        "report":result["report"],
        "execution_result":result["execution_result"]
    }

@app.post("/chat", response_model=ChatResponse)
async def chat_with_db(payload: ChatRequest) -> ChatResponse:
    """Answers natural-language analytics questions against incidents.db."""
    try:
        answer = await ask_incidents_db(payload.question, payload.thread_id)
        return ChatResponse(answer=answer, thread_id=payload.thread_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Chat agent error: {e}")