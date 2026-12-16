"""Negative-path authorization tests for the SLA API (#1203).

Covers unauthenticated (missing / invalid bearer token) and wrong-role access
for representative SLA endpoints. Runtime logic lives in the shared auth
dependencies; these tests only pin the HTTP contract.
"""
import pytest

STATUS_URL = "/api/v1/sla/status"
STATUS_PARAMS = {
    "outage_id": "out-1203",
    "severity": "critical",
    "mttr_minutes": 10,
}
CONFIG_PAYLOAD = {
    "threshold_minutes": 30,
    "penalty_per_minute": 10,
    "reward_base": 100,
    "asset_code": "XLM",
    "asset_issuer": None,
}


@pytest.mark.parametrize("headers", [
    {},
    {"Authorization": "Token fake-token"},
])
def test_status_rejects_missing_or_malformed_auth(client, headers):
    response = client.get(STATUS_URL, params=STATUS_PARAMS, headers=headers)
    assert response.status_code == 401
    assert "detail" in response.json()


def test_status_rejects_unknown_token(client):
    response = client.get(
        STATUS_URL,
        params=STATUS_PARAMS,
        headers={"Authorization": "Bearer not-a-real-token"},
    )
    assert response.status_code == 401


def test_ratings_requires_authentication(client):
    response = client.get("/api/v1/sla/ratings")
    assert response.status_code == 401


def test_status_forbids_admin_role(client):
    """The status endpoint is engineer-only; an admin token is not an engineer."""
    response = client.get(
        STATUS_URL,
        params=STATUS_PARAMS,
        headers={"Authorization": "Bearer test-admin-token"},
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "Insufficient permissions. Required role: engineer"


def test_update_config_forbids_engineer_role(client):
    """Updating SLA config is admin-only; engineers must be rejected."""
    response = client.put(
        "/api/v1/sla/config/critical",
        json=CONFIG_PAYLOAD,
        headers={"Authorization": "Bearer test-engineer-token"},
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "Insufficient permissions. Required role: admin"
