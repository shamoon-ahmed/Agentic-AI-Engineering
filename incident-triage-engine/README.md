# Autonomous Incident & Support Triage Engine

An automated backend investigation service that receives incoming bug/error webhooks, investigates live customer state and engineering runbooks **in parallel**, validates its own evidence with a bounded self-critique loop, and pauses at a **human-in-the-loop approval gate** before executing any database write action.

**Live demo:** _add your Space link here_

## Web UI

- Live trace of each stage: ticket, lookup, evidence check, diagnosis, approval, outcome.
- Shows the customer record, matched runbooks with scores, and what changed after approval.
- **Ask the data:** a chat panel that answers plain-English questions about customers and logged actions, with memory for follow-ups.
- The page opens immediately while the search models load in the background.
- Lives in `ui/` and needs no changes to `app/`.

### Ticket history

When run through `ui.serve:app`, every submitted ticket is saved to a `tickets` table in `incidents.db` with its status, severity, root cause, proposed fix, citations and timestamps. The table's description is added to the chatbot's schema prompt at startup, so you can ask "How many tickets arrived today?" or "Which tickets were rejected?".

## Architecture

1. **Ingestion (`FastAPI` + `Pydantic v2`):** Validates incoming incident JSON at `POST /webhooks/ticket` and enforces strict structured JSON output (`TriageReport`) from Gemini.
2. **Parallel Investigation (`asyncio.gather` + `LangGraph`):** Concurrently runs:
   - **Read-Only Tool (`MCP` / `FastMCP`):** Queries customer `account_status`, `payment_lock`, and `last_error_code` in SQLite.
   - **Hybrid Retrieval (`bm25s` + `BAAI/bge-small-en-v1.5` + `RRF` + `ms-marco-MiniLM-L-6-v2`):** Combines exact error-code matching (`ERR_504_TIMEOUT`) with semantic search, fuses rankings via Reciprocal Rank Fusion, and reranks top candidates with a cross-encoder.
3. **Self-Critique Guardrail:** Checks the top runbook's `rerank_score`. If evidence is weak (`<= 0.0`) and `retry_count < 1`, the graph enriches the query with the database's `last_error_code` and loops back once. Hard cap prevents infinite retries.
4. **Human Approval Gate (`interrupt` + `MemorySaver`):** Freezes graph state and returns `AWAITING_APPROVAL`. Write actions only run after `POST /webhooks/ticket/{ticket_id}/decide` receives `{"approved": true}`. The action is chosen by the customer’s `last_error_code`:

| Error code | Action |
| :--- | :--- |
| `ERR_504_TIMEOUT` | Reset payment lock |
| `ERR_CARD_DECLINED` | Queue billing update email |
| `ERR_429_RATE_LIMIT` | Temporary rate limit boost |
| `ERR_401_HMAC_MISMATCH` | Rotate webhook secret |
| `ERR_503_POOL_TIMEOUT` | File pool scaling alert |
| `ERR_403_TOKEN_EXPIRED` | Revoke stale sessions |

Actions are recorded in the `action_logs` table. The database is seeded with 20 sample customers.

5. **Analytics Chatbot (`LangChain` agent + Gemini):** `POST /chat` turns a question into SQL, runs it through the `run_read_only_sql` tool and answers from the returned rows. The database is opened read-only, only `SELECT` or `WITH` queries are accepted, and results are capped at 50 rows. `InMemorySaver` keeps conversation history per `thread_id`.

```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"question": "How many actions were logged this week?", "thread_id": "demo-1"}'
```

Example questions:

- Which accounts are suspended?
- Who has a payment lock?
- How many customers are on each plan?
- Which action has run most often?

The chatbot reads the `customers` and `action_logs` tables. It does not read runbooks or triage reports, and rejected fixes are not logged.

## Benchmark & Evaluation Results

Evaluated via `uv run pytest -v -s` against a 10-case golden dataset (`tests/golden_dataset.json`) mixing exact error codes and plain-English symptoms:

| Metric | Result | Threshold / Gate |
| :--- | :--- | :--- |
| **Top-1 Retrieval Accuracy** | `90.00%` (9/10) | — |
| **NDCG@10** | `0.9000` | `>= 0.90` |
| **Guardrail Unit Tests** | `2/2 PASSED` | Retry once, stop at cap |

## Known Limitations & Fixes

1. **Duplicate model loading in pytest:** `test_guardrails.py` imports `app.graph` (which instantiates `HybridRunbookRetriever` at module load time) and `test_retrieval.py` creates a second instance, causing the test suite to load HuggingFace weights twice (~44s total). *Next fix:* Lazy-load the retriever inside a factory or share it via a `pytest` session fixture.
2. **In-memory checkpointing:** `MemorySaver` stores paused approval threads in RAM, so restarting the server clears pending tickets and chat history. *Next fix:* Swap to `SqliteSaver` or `PostgresSaver` for persistent approval queues.

## Quickstart

### Option 1: Run locally with `uv`
```bash
# 1. Create .env with your key
echo "GEMINI_API_KEY=your_key_here" > .env

# 2. Initialize DB and start FastAPI
uv run python -m app.database
uv run uvicorn ui.serve:app

# 3. Open http://localhost:8000/ui
```

### Option 2: Run with Docker

Make sure **Docker Desktop** is open and running, then follow these steps:

```bash
# 1. Create a .env file with your Gemini API key
echo "GEMINI_API_KEY=your_key_here" > .env

# 2. Build and start the container
docker compose up --build
```

The Docker Compose setup serves the API only. Once the server is up, open http://localhost:8000/docs in your browser to test the workflow:

1. Trigger POST `/webhooks/ticket` with a sample incident ticket.

2. Inspect the `AWAITING_APPROVAL` report returned by the agent.

3. Approve or reject the action via POST `/webhooks/ticket/{ticket_id}/decide`.

## Deploying the demo

`ui/Dockerfile.hf` builds the app for a Hugging Face Docker Space. Set `GEMINI_API_KEY` as a Space secret. With `PUBLIC_DEMO=1`, tickets are limited to 10 per visitor per hour and 200 per day, chat is limited to 20 questions per visitor per hour and 200 per day, and customer data is reset for each new ticket. These limits are held in memory, so a restart clears them.