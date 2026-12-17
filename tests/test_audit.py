"""Tests for the audit API (app/api/v1/endpoints/audit.py).

Issue #1209: negative-path permission checks. Audit endpoints are admin only,
so missing or malformed credentials must produce 401 and an authenticated
non-admin must produce 403.

Issue #1210: boundary tests for the limit and offset query parameters of the
audit list endpoint (limit 1..500, offset >= 0).

Tests are black box against /api/v1.
"""

import uuid

import pytest

from app.services.audit_log import audit_log

AUDIT = "/api/v1/audit"
AUDIT_TRACE = "/api/v1/audit/trace"

ADMIN = {"Authorization": "Bearer test-admin-token"}
ENGINEER = {"Authorization": "Bearer test-engineer-token"}

# Representative endpoints. The trace URL carries a filter so that a request
# that wrongly passed authorization would not be stopped by the 400 filter check.
PROTECTED_URLS = [AUDIT, f"{AUDIT_TRACE}?outage_id=outage-1"]


# --------------------------------------------------------------------------- #
# Issue #1209: unauthenticated and forbidden access
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("url", PROTECTED_URLS)
def test_missing_authorization_header_is_401(client, url):
    response = client.get(url)

    assert response.status_code == 401
    assert response.json() == {"detail": "Missing Authorization header"}


@pytest.mark.parametrize("url", PROTECTED_URLS)
@pytest.mark.parametrize("header", ["Basic dXNlcjpwYXNz", "Token abc", "bearer lowercase-scheme", "Bearer"])
def test_malformed_authorization_header_is_401(client, url, header):
    response = client.get(url, headers={"Authorization": header})

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid Authorization header"}


@pytest.mark.parametrize("url", PROTECTED_URLS)
@pytest.mark.parametrize("token", ["not-a-real-token", "test-admin-token-but-wrong", "x"])
def test_unknown_bearer_token_is_401(client, url, token):
    response = client.get(url, headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid or expired token"}


@pytest.mark.parametrize("url", PROTECTED_URLS)
def test_non_admin_role_is_403(client, url):
    response = client.get(url, headers=ENGINEER)

    assert response.status_code == 403
    assert response.json() == {"detail": "Insufficient permissions. Required role: admin"}


def test_forbidden_trace_request_is_not_audit_logged(client):
    """A rejected caller must not leave a trace.accessed record behind."""
    before = len(audit_log.list(event_type_prefix="trace.accessed", limit=500))

    response = client.get(f"{AUDIT_TRACE}?outage_id=outage-1", headers=ENGINEER)

    assert response.status_code == 403
    assert len(audit_log.list(event_type_prefix="trace.accessed", limit=500)) == before


@pytest.mark.parametrize("url", PROTECTED_URLS)
def test_rejected_requests_carry_correlation_header(client, url):
    """Auth failures are still traceable: the correlation id header is present."""
    response = client.get(url)

    assert response.status_code == 401
    assert response.headers.get("X-Correlation-ID")


def test_admin_is_authorized_positive_control(client):
    """Guards against the negative tests passing only because everything is denied."""
    assert client.get(AUDIT, headers=ADMIN).status_code == 200
    # Authorized but no filter given: the endpoint's own 400, not an auth error.
    assert client.get(AUDIT_TRACE, headers=ADMIN).status_code == 400


# --------------------------------------------------------------------------- #
# Issue #1210: query parameter boundaries on GET /audit
# --------------------------------------------------------------------------- #

LIMIT_MIN = 1
LIMIT_MAX = 500


def _assert_validation_error(response, param, error_type):
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["message"] == "Request validation failed"
    assert [(d["loc"], d["type"]) for d in body["details"]] == [(["query", param], error_type)]


@pytest.fixture
def seeded_prefix():
    """Three audit events under a unique prefix, so counts are not polluted by other tests."""
    prefix = f"test1210.{uuid.uuid4().hex[:10]}."
    for index in range(3):
        audit_log.log(f"{prefix}event{index}", details={"index": index})
    return prefix


@pytest.mark.parametrize("limit", [LIMIT_MIN, LIMIT_MIN + 1, 50, LIMIT_MAX - 1, LIMIT_MAX])
def test_limit_inside_bounds_is_accepted(client, limit):
    response = client.get(AUDIT, params={"limit": limit}, headers=ADMIN)

    assert response.status_code == 200
    assert isinstance(response.json(), list)
    assert len(response.json()) <= limit


@pytest.mark.parametrize(
    "limit,error_type",
    [
        (LIMIT_MIN - 1, "greater_than_equal"),
        (-1, "greater_than_equal"),
        (-1000, "greater_than_equal"),
        (LIMIT_MAX + 1, "less_than_equal"),
        (10_000, "less_than_equal"),
        ("abc", "int_parsing"),
        ("1.5", "int_parsing"),
        ("", "int_parsing"),
    ],
)
def test_limit_outside_bounds_is_422(client, limit, error_type):
    response = client.get(AUDIT, params={"limit": limit}, headers=ADMIN)

    _assert_validation_error(response, "limit", error_type)


@pytest.mark.parametrize("offset", [0, 1, 100, 1_000_000])
def test_offset_at_or_above_zero_is_accepted(client, offset):
    response = client.get(AUDIT, params={"offset": offset}, headers=ADMIN)

    assert response.status_code == 200
    assert isinstance(response.json(), list)


@pytest.mark.parametrize(
    "offset,error_type",
    [
        (-1, "greater_than_equal"),
        (-1000, "greater_than_equal"),
        ("abc", "int_parsing"),
        ("1.5", "int_parsing"),
        ("", "int_parsing"),
    ],
)
def test_offset_below_zero_or_invalid_is_422(client, offset, error_type):
    response = client.get(AUDIT, params={"offset": offset}, headers=ADMIN)

    _assert_validation_error(response, "offset", error_type)


def test_both_params_invalid_reports_both(client):
    response = client.get(AUDIT, params={"limit": 0, "offset": -1}, headers=ADMIN)

    assert response.status_code == 422
    locations = sorted(tuple(d["loc"]) for d in response.json()["details"])
    assert locations == [("query", "limit"), ("query", "offset")]


def test_defaults_apply_when_params_omitted(client):
    response = client.get(AUDIT, headers=ADMIN)

    assert response.status_code == 200
    assert len(response.json()) <= 50  # documented default limit


def test_limit_boundaries_slice_results(client, seeded_prefix):
    params = {"event_type_prefix": seeded_prefix}

    smallest = client.get(AUDIT, params={**params, "limit": LIMIT_MIN}, headers=ADMIN)
    exact = client.get(AUDIT, params={**params, "limit": 3}, headers=ADMIN)
    largest = client.get(AUDIT, params={**params, "limit": LIMIT_MAX}, headers=ADMIN)

    assert len(smallest.json()) == 1
    assert len(exact.json()) == 3
    assert len(largest.json()) == 3  # only three events exist under this prefix


def test_offset_boundaries_slice_results(client, seeded_prefix):
    params = {"event_type_prefix": seeded_prefix}

    first_page = client.get(AUDIT, params={**params, "limit": 2, "offset": 0}, headers=ADMIN).json()
    second_page = client.get(AUDIT, params={**params, "limit": 2, "offset": 2}, headers=ADMIN).json()
    past_end = client.get(AUDIT, params={**params, "limit": 2, "offset": 3}, headers=ADMIN).json()
    far_past_end = client.get(AUDIT, params={**params, "limit": 2, "offset": 1_000_000}, headers=ADMIN).json()

    assert len(first_page) == 2
    assert len(second_page) == 1
    assert past_end == []
    assert far_past_end == []

    first_ids = {entry["id"] for entry in first_page}
    second_ids = {entry["id"] for entry in second_page}
    assert first_ids.isdisjoint(second_ids)
    assert len(first_ids | second_ids) == 3


def test_validation_runs_before_the_audit_log_is_queried(client):
    """A 422 for a bad bound must not depend on how many records exist."""
    response = client.get(AUDIT, params={"limit": LIMIT_MAX + 1, "event_type_prefix": "no-such."}, headers=ADMIN)

    _assert_validation_error(response, "limit", "less_than_equal")
