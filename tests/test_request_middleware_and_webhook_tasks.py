"""Edge-case tests for request_middleware (#1262, Celery DLQ routing) and
webhook_tasks (#1263)."""
from types import SimpleNamespace

from celery.exceptions import MaxRetriesExceededError

from app.middleware.request import _is_final_failure, _serialize_payload
from app.tasks.webhook_tasks import _retry_backoff_countdown


def _task(retries, max_retries):
    return SimpleNamespace(request=SimpleNamespace(retries=retries), max_retries=max_retries)


def test_failure_is_final_when_budget_exhausted_or_first_attempt():
    assert _is_final_failure(_task(5, 5)) is True
    assert _is_final_failure(_task(0, 3)) is True


def test_failure_mid_retry_is_not_final_unless_max_retries_exceeded():
    assert _is_final_failure(_task(2, 5)) is False
    assert _is_final_failure(_task(2, 5), MaxRetriesExceededError()) is True


def test_failure_with_missing_request_defaults_to_final():
    assert _is_final_failure(SimpleNamespace()) is True


def test_serialize_payload_handles_none_objects_and_circular_values():
    assert _serialize_payload(None) is None
    assert _serialize_payload({"id": 1}) == '{"id": 1}'
    circular = []
    circular.append(circular)
    assert _serialize_payload(circular) == "[[...]]"


def test_retry_backoff_grows_exponentially_and_is_capped():
    assert [_retry_backoff_countdown(n) for n in range(4)] == [5, 15, 45, 135]
    assert _retry_backoff_countdown(10) == 600
