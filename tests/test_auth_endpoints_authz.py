"""Negative auth tests for the /api/v1/auth endpoints.

Locks permission and role enforcement on the auth API so it cannot silently
regress:

* every protected auth route rejects missing / malformed / unknown credentials
  with 401, and only an explicit allowlist of routes is public;
* admin-only routes reject an authenticated engineer with 403;
* the right caller gets through, proving the 401/403 come from auth.
"""

import re

import pytest
from fastapi.routing import APIRoute

from app.main import app

AUTH = "/api/v1/auth"
EMAIL = "someone@example.com"

ADMIN = {"Authorization": "Bearer test-admin-token"}
ENGINEER = {"Authorization": "Bearer test-engineer-token"}

MISSING_HEADER = pytest.param({}, "Missing Authorization header", id="missing_header")
INVALID_SCHEME = pytest.param({"Authorization": "Basic abc"}, "Invalid Authorization header", id="invalid_scheme")
INVALID_TOKEN = pytest.param({"Authorization": "Bearer nope"}, "Invalid or expired token", id="invalid_token")
BAD_CREDENTIALS = [MISSING_HEADER, INVALID_SCHEME, INVALID_TOKEN]

# Routes that are reachable without a bearer token by design. Adding a public
# auth route must be a deliberate change to this list.
PUBLIC_ROUTES = {
    ("POST", f"{AUTH}/register"),
    ("POST", f"{AUTH}/login"),
    ("POST", f"{AUTH}/refresh"),  # authenticates with the refresh token in the body
    ("GET", f"{AUTH}/ping"),
    ("POST", f"{AUTH}/logout"),  # tested separately below
}

ADMIN_ONLY = [
    ("GET", f"{AUTH}/admin/sessions/{EMAIL}"),
    ("POST", f"{AUTH}/admin/logout-all/{EMAIL}"),
]


def _protected_auth_routes():
    routes = set()
    for route in app.routes:
        if not isinstance(route, APIRoute) or not route.path.startswith(AUTH):
            continue
        path = re.sub(r"\{email(:\w+)?\}", EMAIL, route.path)
        for method in route.methods - {"HEAD", "OPTIONS"}:
            if (method, path) not in PUBLIC_ROUTES:
                routes.add((method, path))
    return sorted(routes)


PROTECTED_ROUTES = _protected_auth_routes()


def _route_id(method, path):
    return f"{method} {path.replace(AUTH, '')}"


def _send(client, method, path, headers):
    # Mutating requests carry a JSON body so the Content-Type middleware (415)
    # does not answer before auth does.
    kwargs = {"json": {}} if method in {"POST", "PUT", "PATCH"} else {}
    return client.request(method, path, headers=headers, **kwargs)


def test_protected_route_discovery():
    """Sanity check: the discovered set covers the known protected routes."""
    expected = {
        ("GET", f"{AUTH}/me"),
        ("PATCH", f"{AUTH}/me/profile"),
        ("GET", f"{AUTH}/sessions"),
        ("POST", f"{AUTH}/logout-all"),
        *ADMIN_ONLY,
    }
    assert expected <= set(PROTECTED_ROUTES)


@pytest.mark.parametrize("headers,detail", BAD_CREDENTIALS)
@pytest.mark.parametrize("method,path", PROTECTED_ROUTES, ids=[_route_id(m, p) for m, p in PROTECTED_ROUTES])
def test_protected_auth_routes_reject_bad_credentials_with_401(client, method, path, headers, detail):
    response = _send(client, method, path, headers)

    assert response.status_code == 401, response.text
    assert response.json()["detail"] == detail


@pytest.mark.parametrize("method,path", ADMIN_ONLY, ids=[_route_id(m, p) for m, p in ADMIN_ONLY])
def test_admin_only_auth_routes_reject_engineer_with_403(client, method, path):
    response = _send(client, method, path, ENGINEER)

    assert response.status_code == 403, response.text
    assert response.json()["detail"] == "Insufficient permissions. Required role: admin"


@pytest.mark.parametrize("method,path", ADMIN_ONLY, ids=[_route_id(m, p) for m, p in ADMIN_ONLY])
def test_admin_only_auth_routes_allow_admin(client, method, path):
    """Positive control: an admin passes the role check."""
    response = _send(client, method, path, ADMIN)

    assert response.status_code == 200, response.text


@pytest.mark.parametrize(
    "method,path",
    [("GET", f"{AUTH}/me"), ("GET", f"{AUTH}/sessions")],
    ids=["GET /me", "GET /sessions"],
)
@pytest.mark.parametrize("headers", [ENGINEER, ADMIN], ids=["engineer", "admin"])
def test_self_service_auth_routes_allow_any_authenticated_role(client, method, path, headers):
    """Self-service routes need a valid token, not a specific role."""
    response = _send(client, method, path, headers)

    assert response.status_code == 200, response.text


@pytest.mark.parametrize("headers,detail", [MISSING_HEADER, INVALID_SCHEME])
def test_logout_requires_a_bearer_header(client, headers, detail):
    response = client.post(f"{AUTH}/logout", json={}, headers=headers)

    assert response.status_code == 401, response.text
    assert response.json()["detail"] == detail


def test_refresh_rejects_unknown_refresh_token_with_401(client):
    response = client.post(f"{AUTH}/refresh", json={"refresh_token": "not-a-real-token"})

    assert response.status_code == 401, response.text
    assert response.json()["detail"] == "Invalid or expired refresh token"
