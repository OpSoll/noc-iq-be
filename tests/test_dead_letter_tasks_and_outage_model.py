"""Edge-case tests for dead_letter_tasks (#1266) and outage_model (#1267)."""
from datetime import datetime, timedelta, timezone

from app.models.outage import Outage
from app.tasks import dead_letter
from app.tasks.celery_app import celery_app


def test_publish_is_skipped_in_eager_mode(monkeypatch):
    monkeypatch.setattr(dead_letter.settings, "CELERY_TASK_ALWAYS_EAGER", True)
    assert dead_letter.publish_to_dead_letter_queue({"id": "t1", "task": "x"}) is True


def test_publish_failure_returns_false_instead_of_raising(monkeypatch):
    def broken_connection(*args, **kwargs):
        raise ConnectionError("broker down")

    monkeypatch.setattr(dead_letter.settings, "CELERY_TASK_ALWAYS_EAGER", False)
    monkeypatch.setattr(celery_app, "connection_or_acquire", broken_connection)
    assert dead_letter.publish_to_dead_letter_queue({"id": "t2", "task": "x"}) is False


def _outage(**overrides):
    data = dict(
        id="o1", site_name="Lagos-1", severity="high", status="open",
        detected_at=datetime(2024, 1, 1, 10, 0), description="fibre cut", affected_services=["data"],
    )
    data.update(overrides)
    return Outage(**data)


def test_naive_and_offset_timestamps_are_normalised_to_utc():
    outage = _outage(resolved_at=datetime(2024, 1, 1, 13, 30, tzinfo=timezone(timedelta(hours=2))))
    assert outage.detected_at.tzinfo == timezone.utc
    assert outage.resolved_at == datetime(2024, 1, 1, 11, 30, tzinfo=timezone.utc)


def test_duration_minutes_happy_path_and_unresolved():
    assert _outage(resolved_at=datetime(2024, 1, 1, 11, 30, 59)).duration_minutes == 90
    assert _outage().duration_minutes is None


def test_duration_never_negative_when_resolved_before_detected():
    assert _outage(resolved_at=datetime(2024, 1, 1, 9, 0)).duration_minutes == 0
