"""Tests for the audit API (app/api/v1/endpoints/audit.py).

Issue #1209: negative-path permission checks. Audit endpoints are admin only,
so missing or malformed credentials must produce 401 and an authenticated
non-admin must produce 403. Tests are black box against /api/v1.
"""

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
