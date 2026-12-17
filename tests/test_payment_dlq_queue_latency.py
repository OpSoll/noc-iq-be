"""Edge-case tests for payment_dlq (#1242) and queue_latency (#1243)."""
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.services import payment_dlq, queue_latency


def _payment():
    return SimpleNamespace(
        id="p1", transaction_hash="h", from_address="GA", to_address="GB", amount=5.0,
        asset_code="XLM", retry_count=2, outage_id="o1", sla_result_id="s1", status="failed",
    )


def test_route_to_dlq_uses_overrides_and_marks_payment(monkeypatch):
    fake_taxonomy = SimpleNamespace(
        parse_horizon_error=lambda resp: [],
        primary_retry_class=lambda tags: SimpleNamespace(value="permanent"),
    )
    monkeypatch.setattr(payment_dlq, "stellar_error_taxonomy", fake_taxonomy)
    db, payment = MagicMock(), _payment()
    entry = payment_dlq.route_to_dlq(db, payment, error_code="tx_bad_seq", error_description="bad seq")
    assert entry.error_code == "tx_bad_seq" and entry.retry_class == "permanent"
    assert entry.raw_horizon_response is None
    assert payment.status == payment_dlq.PaymentStatus.dead_letter.value
    db.add.assert_called_once_with(entry)
    db.commit.assert_called_once()


def test_resubmit_missing_entry_returns_none():
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = None
    assert payment_dlq.resubmit_dlq_entry(db, "missing") is None
    db.commit.assert_not_called()


def test_latency_records_wait_and_execution(monkeypatch):
    recorded = []
    monkeypatch.setattr(queue_latency.metrics, "record_histogram", lambda name, value, labels: recorded.append(name))
    tracker = queue_latency.QueueLatencyTracker("sla")
    tracker.mark_enqueued()
    tracker.mark_started()
    tracker.mark_finished()
    assert recorded == ["sla_queue_wait_ms", "sla_execution_ms"]


def test_latency_without_enqueue_or_start_records_nothing(monkeypatch):
    recorded = []
    monkeypatch.setattr(queue_latency.metrics, "record_histogram", lambda *a: recorded.append(a))
    tracker = queue_latency.QueueLatencyTracker("webhook")
    tracker.mark_finished()  # never started
    tracker.mark_started()  # never enqueued
    assert recorded == []
