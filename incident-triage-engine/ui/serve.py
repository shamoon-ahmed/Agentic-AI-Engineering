"""Serves the UI and a live progress stream next to the existing API.

    uv run uvicorn ui.serve:app --reload    ->    http://localhost:8000/ui
"""
import json
from pathlib import Path

from fastapi.responses import FileResponse, StreamingResponse

from app.graph import triage_graph
from app.main import app
from app.mcp_server import get_customer_status
from app.schemas import TicketInput

PAGE = Path(__file__).parent / "index.html"


@app.get("/ui", include_in_schema=False)
def ui() -> FileResponse:
    return FileResponse(PAGE)


@app.get("/ui/customer/{customer_id}", include_in_schema=False)
def customer(customer_id: str) -> dict:
    return get_customer_status(customer_id)


@app.post("/ui/investigate", include_in_schema=False)
async def investigate(ticket: TicketInput) -> StreamingResponse:
    # Same starting state as POST /webhooks/ticket in app/main.py
    state = {
        **ticket.model_dump(),
        "search_query": f"{ticket.title} {ticket.description}",
        "db_record": {}, "runbooks": [], "retry_count": 0,
        "needs_retry": False, "report": {}, "execution_result": {},
    }
    config = {"configurable": {"thread_id": ticket.ticket_id}}

    async def events():
        try:
            async for update in triage_graph.astream(state, config=config, stream_mode="updates"):
                for node, data in update.items():
                    if node == "__interrupt__":
                        continue
                    if node == "investigate":
                        books = [{"doc_id": b["doc_id"], "score": b["rerank_score"]} for b in data["runbooks"]]
                        data = {"db_record": data["db_record"], "runbooks": books}
                    yield json.dumps({"node": node, "data": data}) + "\n"
        except Exception as exc:
            yield json.dumps({"node": "error", "data": {"message": str(exc)}}) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson")