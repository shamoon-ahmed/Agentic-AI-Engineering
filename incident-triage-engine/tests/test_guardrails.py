from app.graph import critique_node, route_after_critique

def test_critique_triggers_one_retry_on_weak_evidence():

    """When top runbook score <= 0 and retry_count == 0, enrich query with DB error code."""

    fake_state = {
        "title": "Checkout issue",
        "description": "Something broke when I clicked pay",
        "search_query": "Checkout issue Something broke when I clicked pay",
        "db_record": {"last_error_code": "ERR_504_TIMEOUT"},
        "runbooks": [{"doc_id": "rb_06_session_expiry.md", "rerank_score": -2.4}],
        "retry_count": 0,
    }

    update = critique_node(fake_state)

    assert update["needs_retry"] is True
    assert update["retry_count"] == 1
    assert "ERR_504_TIMEOUT" in update["search_query"] 

    next_node = route_after_critique({**fake_state, **update})
    assert next_node == "investigate"

def test_critique_stops_after_max_retries():

    """Even if retrieval score is still poor, stop looping once retry_count == 1."""

    fake_state = {
        "title": "Unknown weird bug",
        "description": "Nothing matches any runbook",
        "search_query": "Unknown weird bug ERR_999_UNKNOWN",
        "db_record": {"last_error_code": "ERR_999_UNKNOWN"},
        "runbooks": [{"doc_id": "rb_06_session_expiry.md", "rerank_score": -4.1}],
        "retry_count": 1,
    }

    update = critique_node(fake_state)
    assert update["needs_retry"] is False

    next_node = route_after_critique({**fake_state, **update})
    assert next_node == "synthesize"