# Autonomous Incident & Support Triage Engine

Receives a support ticket, checks the customer's live record and the engineering runbooks **in parallel**, checks the strength of the retrieved evidence, proposes a fix and **waits for human approval** before running any write action.

https://github.com/user-attachments/assets/221cf239-b84b-4c86-991a-1c78a968f114

**Tech stack:** Python, FastAPI, Pydantic, LangGraph, LangChain, Gemini, sentence-transformers, bm25s, SQLite, MCP SDK, LangSmith, Docker, uv.

## Features

- Live trace of each ticket: received, lookup, evidence check, diagnosis, approval, outcome.
- Human approval gate before any database change.
- Chat panel that answers plain-English questions about customers, actions and tickets, with follow-up memory.
- Charts of tickets and approved actions per day, and actions by type.
- The page opens immediately while the search models load in the background.

## Architecture

1. **Ingestion:** FastAPI and Pydantic validate the ticket. Gemini returns a structured `TriageReport`.
2. **Parallel investigation:** `asyncio.gather` inside a LangGraph node runs:
   - a read-only customer lookup in SQLite;
   - hybrid runbook retrieval: BM25 and `BAAI/bge-small-en-v1.5` embeddings, combined with Reciprocal Rank Fusion, then reranked by `ms-marco-MiniLM-L-6-v2`.
3. **Score-based evidence check:** if the top rerank score is `0.0` or lower, the search runs once more with the customer's `last_error_code` added to the query.
4. **Approval gate:** LangGraph `interrupt` pauses the workflow until `POST /webhooks/ticket/{ticket_id}/decide`. The action is chosen by `last_error_code`, not by the model's text:

| Error code | Action on approval |
| :--- | :--- |
| `ERR_504_TIMEOUT` | Reset payment lock |
| `ERR_CARD_DECLINED` | Queue billing update email (logged only) |
| `ERR_429_RATE_LIMIT` | Grant +60 RPM temporary boost |
| `ERR_401_HMAC_MISMATCH` | Rotate webhook secret |
| `ERR_503_POOL_TIMEOUT` | File pool scaling task (logged only) |
| `ERR_403_TOKEN_EXPIRED` | Revoke stale sessions |

5. **Analytics chatbot:** `POST /chat` uses a LangChain agent that writes SQL and runs it on a read-only connection (`SELECT`/`WITH` only, at most 50 rows). It reads `customers`, `action_logs` and, when run through `ui.serve`, `tickets`.

The tools are defined with the MCP SDK and called in-process by the workflow.

## Quickstart

Create a `.env` file containing `GEMINI_API_KEY=your_key_here`, then:

```bash
uv run python -m app.database
uv run uvicorn ui.serve:app
```

Open http://localhost:8000/ui. The sample database has 20 fictional customers.

**Docker (API only, no web UI):** `docker compose up --build`, then open http://localhost:8000/docs.

## Observability & Tracing (LangSmith)

All triage runs and database analytics queries are traced end-to-end with **LangSmith**, providing per-node latency breakdowns, token usage, cost tracking, and full state inspection across the LangGraph pipeline.

![LangSmith End-to-End Trace](langsmith-trace.png)

### Key Metrics from the Trace Above (`ERR_504_TIMEOUT`)
* **Total latency:** `4.04s` (`investigate` DB + hybrid retrieval in **`0.26s`**, `critique` + conditional routing in **`0.00s`**, `synthesize` LLM call in **`3.42s`**, `approval_gate` pause in **`0.01s`**)
* **Token usage & cost:** `659 tokens` (**`$0.0006`** per triage run)
* **Structured output validation:** Enforced via `PydanticOutputParser` (`0.00s`) before pausing at the human-in-the-loop approval gate.
* **Bottleneck insight:** ~85% of total runtime is spent in the single `ChatGoogleGenerativeAI` call (`3.41s`), confirming that local hybrid retrieval and deterministic routing add negligible overhead.

Add these to `.env` to record each LangGraph run and chatbot call, including steps, inputs, outputs, timing and token use:

```
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your_langsmith_key
LANGSMITH_PROJECT=incident-triage-engine
```

## Evaluation

Run `uv run pytest -v -s` (needs the `.env` file). The retrieval set has 10 queries over 6 runbooks, so treat it as a sanity check rather than a benchmark.

| Metric | Result | Gate |
| :--- | :--- | :--- |
| Top-1 retrieval accuracy | 100.00% | none |
| NDCG@4 | 1.0000 | at least 0.90 |
| Evidence check unit tests | 2/2 | retry once, then stop |

## Public demo mode

`PUBLIC_DEMO=1` limits tickets to 10 per visitor per hour and chat to 20, each with a cap of 200 per day. Customer data is reset for each new ticket sent through the UI. `ui/Dockerfile.hf` builds the app for a Hugging Face Docker Space.

## Known limitations

| Limitation | Why it is this way | Next step |
| :--- | :--- | :--- |
| No login: anyone who can reach the API can approve | The focus is the triage workflow, on fictional data | Authentication and reviewer roles |
| Paused approvals and chat memory are lost on restart | In-memory checkpointing keeps setup simple | `SqliteSaver` or `PostgresSaver` |
| Actions follow the error code, so they can differ from the model's wording | The model cannot choose which write runs | Show the exact action in the report |
| Running the MCP server on its own exposes write tools without approval | Approval is enforced in the LangGraph workflow | Enforce approval inside the tools |
| Email and infrastructure actions are only logged | No real email or infra service is connected | Add integrations |
| Small evaluation set, mostly containing error codes | Enough to catch obvious regressions | Add harder queries without codes |
