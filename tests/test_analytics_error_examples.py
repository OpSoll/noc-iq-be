"""Guard: analytics OpenAPI error examples must match the real error payloads.

Every 400/401/403/404/422 example documented on the key analytics endpoints is
replayed against the live API and compared with the documented body, so client
integrators can rely on the examples shown in /docs.
"""

import pytest

from openapi_error_replay import assert_matches_documented_error, documented_examples

ADMIN = {"Authorization": "Bearer test-admin-token"}
ENGINEER = {"Authorization": "Bearer test-engineer-token"}
BASIC = {"Authorization": "Basic abc"}
BAD_TOKEN = {"Authorization": "Bearer nope"}

SLA_TRENDS = "/api/v1/analytics/sla-trends"
DASHBOARD = "/api/v1/sla/analytics/dashboard"
TRENDS = "/api/v1/sla/analytics/trends"
PERFORMANCE = "/api/v1/sla/performance/aggregation"
SNAPSHOT = "/api/v1/sla/analytics/snapshot"
REBUILD = "/api/v1/sla/analytics/snapshot/rebuild"

DOCUMENTED_ENDPOINTS = [
    (SLA_TRENDS, "get"),
    (DASHBOARD, "get"),
    (TRENDS, "get"),
    (PERFORMANCE, "get"),
    (SNAPSHOT, "get"),
    (REBUILD, "post"),
]


def _auth_cases(path: str, method: str, wrong_role: dict, **extra):
    """401/403 replay cases shared by every analytics endpoint."""
    return {
        (path, method, 401, "missing_authorization"): {"url": path, **extra},
        (path, method, 401, "invalid_scheme"): {"url": path, "headers": BASIC, **extra},
        (path, method, 401, "invalid_token"): {"url": path, "headers": BAD_TOKEN, **extra},
        (path, method, 403, "insufficient_role"): {"url": path, "headers": wrong_role, **extra},
    }


# (path, method, status, example key) -> request that reproduces it.
# require_role matches roles exactly, so an admin is rejected by engineer-only
# endpoints and an engineer by admin-only ones.
CASES = {
    **_auth_cases(SLA_TRENDS, "get", ADMIN),
    (SLA_TRENDS, "get", 422, "invalid_group_by"): {"url": f"{SLA_TRENDS}?group_by=yearly", "headers": ENGINEER},
    (SLA_TRENDS, "get", 422, "days_too_large"): {"url": f"{SLA_TRENDS}?days=366", "headers": ENGINEER},
    **_auth_cases(DASHBOARD, "get", ADMIN),
    **_auth_cases(TRENDS, "get", ADMIN),
    (TRENDS, "get", 400, "invalid_bucket"): {"url": f"{TRENDS}?bucket=year", "headers": ENGINEER},
    (TRENDS, "get", 400, "unknown_timezone"): {"url": f"{TRENDS}?tz=Mars/Base", "headers": ENGINEER},
    (TRENDS, "get", 422, "days_too_small"): {"url": f"{TRENDS}?days=0", "headers": ENGINEER},
    (TRENDS, "get", 422, "days_too_large"): {"url": f"{TRENDS}?days=91", "headers": ENGINEER},
    **_auth_cases(PERFORMANCE, "get", ADMIN),
    (PERFORMANCE, "get", 400, "inverted_date_range"): {
        "url": f"{PERFORMANCE}?start_date=2026-02-01&end_date=2026-01-01",
        "headers": ENGINEER,
    },
    (PERFORMANCE, "get", 422, "invalid_start_date"): {
        "url": f"{PERFORMANCE}?start_date=notadate",
        "headers": ENGINEER,
    },
    **_auth_cases(SNAPSHOT, "get", ADMIN),
    (SNAPSHOT, "get", 404, "snapshot_not_found"): {
        "url": f"{SNAPSHOT}?snapshot_key=no-such-snapshot-key",
        "headers": ENGINEER,
    },
    # POST needs a JSON body to get past the Content-Type middleware (415).
    **_auth_cases(REBUILD, "post", ENGINEER, json={}),
}


@pytest.mark.parametrize("path,method,status,key", sorted(CASES), ids=lambda v: str(v))
def test_documented_example_matches_live_response(client, path, method, status, key):
    documented = {(s, k): value for s, k, value in documented_examples(path, method)}
    assert (status, key) in documented, f"{method.upper()} {path} does not document {status}/{key}"

    request = CASES[(path, method, status, key)]
    options = {name: value for name, value in request.items() if name != "url"}
    response = client.request(method.upper(), request["url"], **options)

    assert response.status_code == status
    assert_matches_documented_error(response, documented[(status, key)])


@pytest.mark.parametrize("path,method", DOCUMENTED_ENDPOINTS, ids=lambda v: str(v))
def test_every_documented_example_is_verified(path, method):
    """A new example must come with a replay case, otherwise it is unchecked."""
    documented = {(path, method, status, key) for status, key, _ in documented_examples(path, method)}
    assert documented, f"{method.upper()} {path} documents no error examples"
    assert documented <= set(CASES), f"unverified examples: {sorted(documented - set(CASES))}"


def test_analytics_docs_cover_common_error_statuses():
    """Together, the key analytics endpoints document 400, 401, 403, 404 and 422."""
    statuses = {status for path, method in DOCUMENTED_ENDPOINTS for status, _, _ in documented_examples(path, method)}
    assert {400, 401, 403, 404, 422} <= statuses
