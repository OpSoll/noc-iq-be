"""Edge-case tests for payment_model (#1268), webhook_model (#1269) and job_model (#1270)."""
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.models.job import Job, JobErrorDetail, JobResultEnvelope, JobStatus
from app.models.payment import PaymentTransitionError, TimeBounds, validate_transition
from app.models.webhook import Webhook, WebhookDelivery, WebhookDeliveryStatus, WebhookEvent


def test_valid_and_invalid_payment_transitions():
    validate_transition("pending", "confirmed")
    with pytest.raises(PaymentTransitionError) as exc:
        validate_transition("confirmed", "pending")
    assert exc.value.allowed == set()
    with pytest.raises(PaymentTransitionError):
        validate_transition("bogus", "pending")


def test_time_bounds_validation_and_expiry():
    with pytest.raises(ValidationError):
        TimeBounds(min_time=-1)
    with pytest.raises(ValidationError):
        TimeBounds(min_time=200, max_time=100)
    now = datetime(2024, 1, 1, tzinfo=timezone.utc)
    bounds = TimeBounds.default_for_transaction(now)
    assert bounds.max_time == int(now.timestamp()) + 300 and not bounds.is_expired(now)


def test_webhook_enums_and_column_defaults():
    assert WebhookEvent("sla.violation") is WebhookEvent.SLA_VIOLATION
    assert WebhookDeliveryStatus.DEAD_LETTER.value == "dead_letter"
    columns = Webhook.__table__.c
    assert columns.max_retries.default.arg == 3 and columns.is_active.default.arg is True
    assert WebhookDelivery.__table__.c.idempotency_key.unique is True
    with pytest.raises(ValueError):
        WebhookEvent("sla.unknown")


def test_job_defaults_and_envelope():
    columns = Job.__table__.c
    assert columns.status.default.arg == JobStatus.PENDING and columns.max_retries.default.arg == 3
    envelope = JobResultEnvelope(job_id="j", celery_task_id="c", job_type="sla_computation", status="pending")
    assert envelope.progress == 0.0 and envelope.error is None and envelope.audit_critical is False
    with pytest.raises(ValidationError):
        JobErrorDetail(code="X")  # message is required
