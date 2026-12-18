"""Negative auth tests for the jobs API.

Locks role enforcement on /api/v1/jobs so it cannot silently regress:

* every jobs route rejects anonymous / malformed / unknown credentials with 401;
* representative engineer-only and admin-only routes reject the other role
  with 403 (``require_role`` matches roles exactly, so an admin is not an
  engineer and vice versa);
* the right role gets past the auth layer, proving the 401/403 above come from
  auth and not from something else (e.g. route shadowing).
"""

import re

import pytest
from fastapi.routing import APIRoute

from app.main import app

JOBS = "/api/v1/jobs"
JOB_ID = "00000000-0000-0000-0000-000000000001"

ADMIN = {"Authorization": "Bearer test-admin-token"}
ENGINEER = {"Authorization": "Bearer test-engineer-token"}

BAD_CREDENTIALS = [
    pytest.param({}, "Missing Authorization header", id="missing_header"),
    pytest.param({"Authorization": "Basic abc"}, "Invalid Authorization header", id="invalid_scheme"),
    pytest.param({"Authorization": "Bearer nope"}, "Invalid or expired token", id="invalid_token"),
]

# (method, path, request kwargs, required role). Mutating requests send a JSON
# body so the Content-Type middleware (415) does not answer before auth does.
ENGINEER_ONLY = [
    ("GET", JOBS, {}),
    ("GET", f"{JOBS}/{JOB_ID}", {}),
    ("GET", f"{JOBS}/{JOB_ID}/envelope", {}),
    ("GET", f"{JOBS}/{JOB_ID}/progress", {}),
    ("GET", f"{JOBS}/retry-policies", {}),
    ("POST", f"{JOBS}/sla-computation", {"json": {"device_id": "dev-1", "period": "2024-01"}}),
    ("POST", f"{JOBS}/sla-computation/bulk", {"json": {"device_ids": ["dev-1"], "period": "2024-01"}}),
    ("POST", f"{JOBS}/{JOB_ID}/retry", {"json": {}}),
]

ADMIN_ONLY = [
    ("GET", f"{JOBS}/dead-letter", {}),
    ("GET", f"{JOBS}/quarantined", {}),
    ("GET", f"{JOBS}/retention-stats", {}),
    ("DELETE", f"{JOBS}/{JOB_ID}", {}),
    ("POST", f"{JOBS}/cleanup", {"json": {}}),
    ("POST", f"{JOBS}/reclaim-stale-leases", {"json": {}}),
    ("POST", f"{JOBS}/{JOB_ID}/heartbeat?worker_id=w1", {"json": {}}),
]


def _ids(cases):
    return [f"{method} {path.replace(JOBS, '') or '/'}" for method, path, _ in cases]


def _all_jobs_routes():
    """Every (method, concrete path) mounted under /api/v1/jobs."""
    seen = set()
    for route in app.routes:
        if not isinstance(route, APIRoute) or not route.path.startswith(JOBS):
            continue
        # Substitute a UUID for the path parameter (with or without a ``:uuid`` converter).
        path = re.sub(r"\{job_id(:\w+)?\}", JOB_ID, route.path)
        for method in sorted(route.methods - {"HEAD", "OPTIONS"}):
            seen.add((method, path))
    return sorted(seen)


ALL_JOBS_ROUTES = _all_jobs_routes()


def _send(client, method, path, headers, **kwargs):
    if method in {"POST", "PUT", "PATCH"}:
        kwargs.setdefault("json", {})
    return client.request(method, path, headers=headers, **kwargs)


def test_route_discovery_found_jobs_routes():
    assert len(ALL_JOBS_ROUTES) >= len(ENGINEER_ONLY) + len(ADMIN_ONLY)


@pytest.mark.parametrize("headers,detail", BAD_CREDENTIALS)
@pytest.mark.parametrize("method,path", ALL_JOBS_ROUTES, ids=[f"{m} {p.replace(JOBS, '') or '/'}" for m, p in ALL_JOBS_ROUTES])
def test_every_jobs_route_rejects_bad_credentials_with_401(client, method, path, headers, detail):
    response = _send(client, method, path, headers)

    assert response.status_code == 401, response.text
    assert response.json()["detail"] == detail


@pytest.mark.parametrize("method,path,kwargs", ENGINEER_ONLY, ids=_ids(ENGINEER_ONLY))
def test_engineer_only_routes_reject_admin_with_403(client, method, path, kwargs):
    response = _send(client, method, path, ADMIN, **kwargs)

    assert response.status_code == 403, response.text
    assert response.json()["detail"] == "Insufficient permissions. Required role: engineer"


@pytest.mark.parametrize("method,path,kwargs", ADMIN_ONLY, ids=_ids(ADMIN_ONLY))
def test_admin_only_routes_reject_engineer_with_403(client, method, path, kwargs):
    response = _send(client, method, path, ENGINEER, **kwargs)

    assert response.status_code == 403, response.text
    assert response.json()["detail"] == "Insufficient permissions. Required role: admin"


# Read-only routes only: they are safe to execute for real.
AUTHORIZED_READS = [
    ("GET", JOBS, ENGINEER, 200),
    ("GET", f"{JOBS}/retry-policies", ENGINEER, 200),
    ("GET", f"{JOBS}/{JOB_ID}", ENGINEER, 404),
    ("GET", f"{JOBS}/dead-letter", ADMIN, 200),
    ("GET", f"{JOBS}/quarantined", ADMIN, 200),
    ("GET", f"{JOBS}/retention-stats", ADMIN, 200),
]


@pytest.mark.parametrize(
    "method,path,headers,expected",
    AUTHORIZED_READS,
    ids=[f"{m} {p.replace(JOBS, '') or '/'}" for m, p, _, _ in AUTHORIZED_READS],
)
def test_correct_role_passes_auth(client, method, path, headers, expected):
    """Positive control: the required role is let through to the handler."""
    response = client.request(method, path, headers=headers)

    assert response.status_code == expected, response.text


STATIC_GET_ROUTES = [
    ("dead-letter", ADMIN),
    ("quarantined", ADMIN),
    ("retention-stats", ADMIN),
    ("retry-policies", ENGINEER),
]


@pytest.mark.parametrize("path,headers", STATIC_GET_ROUTES, ids=[p for p, _ in STATIC_GET_ROUTES])
def test_static_routes_are_not_shadowed_by_job_id_route(client, path, headers):
    """Regression: GET /jobs/{job_id} used to capture these paths, so they
    answered 422 (job_id is not a UUID) or 403 (engineer role required)
    instead of reaching their own handler."""
    response = client.get(f"{JOBS}/{path}", headers=headers)

    assert response.status_code == 200, response.text
