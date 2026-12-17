"""Edge-case tests for trace (#1244) and trace_guards (#1245)."""
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.services import trace
from app.services.trace_guards import mask, order_timeline, parse_traceparent, task_headers


def _db_returning(payment):
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = payment
    return db


def test_resolve_outage_id_prefers_explicit_id():
    db = MagicMock()
    assert trace._resolve_outage_id(db, outage_id="o1", payment_id="p1") == "o1"
    db.query.assert_not_called()


def test_resolve_outage_id_via_payment_and_missing_payment():
    assert trace._resolve_outage_id(_db_returning(SimpleNamespace(outage_id="o9")), payment_id="p1") == "o9"
    assert trace._resolve_outage_id(_db_returning(None), tx_hash="abc") is None
    assert trace._resolve_outage_id(MagicMock()) is None


def test_serialize_dt_handles_none():
    assert trace._serialize_dt(None) is None
    assert trace._serialize_dt(datetime(2024, 1, 2, 3, 4)) == "2024-01-02T03:04:00"


def test_order_timeline_breaks_timestamp_ties_by_id():
    events = [{"timestamp": 2, "id": "b"}, {"timestamp": 1, "id": "z"}, {"timestamp": 2, "id": "a"}]
    assert [e["id"] for e in order_timeline(events)] == ["z", "a", "b"]


def test_mask_redacts_nested_secrets_case_insensitively():
    masked = mask({"user": "x", "Token": "t", "items": [{"password": "p", "ok": 1}]})
    assert masked == {"user": "x", "Token": "***", "items": [{"password": "***", "ok": 1}]}


def test_task_headers_generate_ids_when_missing():
    headers = task_headers()
    assert len(headers["trace_id"]) == 32 and headers["correlation_id"]
    assert task_headers("t", "c") == {"trace_id": "t", "correlation_id": "c"}


def test_parse_traceparent_valid_invalid_and_oversized():
    valid = "00-" + "a" * 32 + "-" + "b" * 16 + "-01"
    assert parse_traceparent(f"  {valid.upper()} ") == valid
    assert parse_traceparent("garbage") is None
    assert parse_traceparent(None) is None and parse_traceparent("x" * 513) is None
