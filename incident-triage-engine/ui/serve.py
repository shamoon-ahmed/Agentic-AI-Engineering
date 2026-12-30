"""Shows the page at once and loads the models in the background.

    uv run uvicorn ui.serve:app    ->    http://localhost:8000/ui

Set PUBLIC_DEMO=1 on a public server: rate limits, and fresh sample data per ticket.
"""
import json
import logging
import os
import threading
import time
from pathlib import Path

from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

PAGE = Path(__file__).parent / "index.html"
DEMO = os.getenv("PUBLIC_DEMO") == "1"
PER_VISITOR_HOUR, CHAT_PER_VISITOR_HOUR, TOTAL_DAY = 10, 20, 200
log = logging.getLogger("ui")
backend, failed, hits = None, False, []


def use_cached_models() -> None:
    """Skip Hugging Face's online checks when both models are already downloaded."""
    home = Path(os.getenv("HF_HOME", Path.home() / ".cache" / "huggingface"))
    hub = Path(os.getenv("HF_HUB_CACHE", home / "hub"))
    names = ("models--BAAI--bge-small-en-v1.5", "models--cross-encoder--ms-marco-MiniLM-L-6-v2")
    if all(any((hub / n).glob("snapshots/*/model.safetensors")) for n in names):
        os.environ.setdefault("HF_HUB_OFFLINE", "1")


def load() -> None:
    global backend, failed
    try:
        from app.database import get_connection, init_db
        from app.graph import triage_graph
        from app.main import app as api
        from app.mcp_server import get_customer_status
        from app.schemas import TicketInput

        @api.get("/ui/customer/{customer_id}", include_in_schema=False)
        def customer(customer_id: str) -> dict:
            return get_customer_status(customer_id)

        @api.post("/ui/investigate", include_in_schema=False)
        async def investigate(ticket: TicketInput) -> StreamingResponse:
            if DEMO:  # earlier visitors' approvals changed the sample rows
                with get_connection() as conn:
                    conn.execute("DELETE FROM customers")
                init_db()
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
                except Exception:
                    log.exception("Investigation failed")
                    yield json.dumps({"node": "error", "data": {"message": "The investigation failed. Please try again."}}) + "\n"

            return StreamingResponse(events(), media_type="application/x-ndjson")

        backend = api
    except Exception:
        failed = True
        log.exception("The app failed to load")


use_cached_models()  # must run before the model libraries are imported
threading.Thread(target=load, daemon=True).start()


def limited(scope, kind: str, per_visitor: int) -> bool:
    forwarded = dict(scope["headers"]).get(b"x-forwarded-for", b"").decode()
    ip = forwarded.split(",")[-1].strip() or (scope.get("client") or ["?"])[0]
    now = time.time()
    hits[:] = [h for h in hits if now - h[0] < 86400]
    same = [(t, i) for t, i, k in hits if k == kind]
    if len(same) >= TOTAL_DAY or sum(1 for t, i in same if i == ip and now - t < 3600) >= per_visitor:
        return True
    hits.append((now, ip, kind))
    return False


async def app(scope, receive, send):
    if scope["type"] == "lifespan":
        while True:
            message = await receive()
            await send({"type": message["type"] + ".complete"})
            if message["type"] == "lifespan.shutdown":
                return
    if scope["type"] != "http":
        return
    path, method = scope["path"], scope["method"]
    size = int(dict(scope["headers"]).get(b"content-length", 0))
    if path in ("/", "/ui"):
        reply = FileResponse(PAGE)
    elif path == "/ui/ready":
        reply = JSONResponse({"ready": backend is not None, "failed": failed})
    elif path.startswith("/ui/visit/") and method == "POST":
        reason = path.rsplit("/", 1)[-1]
        if reason in ("hiring", "developer", "curious"):
            log.warning("Visitor reason: %s", reason)
        reply = JSONResponse({})
    elif backend is None:
        reply = JSONResponse({"detail": "The app is still loading. Try again shortly."}, 503)
    elif DEMO and size > 10_000:
        reply = JSONResponse({"detail": "That ticket is too long for the demo."}, 413)
    elif DEMO and method == "POST" and path in ("/ui/investigate", "/webhooks/ticket") and limited(scope, "ticket", PER_VISITOR_HOUR):
        reply = JSONResponse({"detail": "Demo limit reached. Please try again later."}, 429)
    elif DEMO and method == "POST" and path.rstrip("/") == "/chat" and limited(scope, "chat", CHAT_PER_VISITOR_HOUR):
        reply = JSONResponse({"detail": "Chat limit reached. Please try again later."}, 429)
    else:
        return await backend(scope, receive, send)
    await reply(scope, receive, send)