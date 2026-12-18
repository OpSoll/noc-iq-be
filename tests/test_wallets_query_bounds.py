"""Query parameter bounds for the /api/v1/wallets endpoints.

The wallets API currently has no collection (list) endpoint: every GET returns
a single wallet resource, and its only query parameter is the boolean
``refresh`` flag. These tests lock:

* the accepted / rejected values of ``refresh`` on every wallet GET endpoint,
  with the standard 422 VALIDATION_ERROR envelope for invalid input;
* a guard so that any list endpoint added to wallets later must declare a
  bounded ``limit`` (and a non-negative ``offset`` if it paginates by offset).
"""

import typing

import pytest
from fastapi.routing import APIRoute

from app.main import app

WALLETS = "/api/v1/wallets"
ENGINEER = {"Authorization": "Bearer test-engineer-token"}
USER_ID = "no-such-user"
ADDRESS = "GABCDEFGHIJKLMNOPQRSTUVWXYZ234567ABCDEFGHIJKLMNOPQRSTUVW"

REFRESH_ENDPOINTS = [
    pytest.param(f"{WALLETS}/{USER_ID}", id="wallet"),
    pytest.param(f"{WALLETS}/{USER_ID}/status", id="status"),
    pytest.param(f"{WALLETS}/{USER_ID}/trustline", id="trustline"),
    pytest.param(f"{WALLETS}/{USER_ID}/funding-state", id="funding_state"),
    pytest.param(f"{WALLETS}/{ADDRESS}/balance", id="balance"),
]

VALID_REFRESH = ["true", "false", "True", "FALSE", "1", "0", "yes", "no", "on", "off"]
INVALID_REFRESH = ["maybe", "2", "-1", "", "truee", "1.0"]


def _assert_validation_error(response, param: str, error_type: str) -> None:
    assert response.status_code == 422, response.text
    body = response.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["message"] == "Request validation failed"
    problems = [d for d in body["details"] if d["loc"] == ["query", param]]
    assert problems, f"no validation detail for query.{param}: {body['details']}"
    assert problems[0]["type"] == error_type


@pytest.mark.parametrize("path", REFRESH_ENDPOINTS)
def test_refresh_is_optional(client, path):
    response = client.get(path, headers=ENGINEER)

    # No wallet exists for the test user, so the handler runs and answers 404.
    assert response.status_code == 404, response.text


@pytest.mark.parametrize("path", REFRESH_ENDPOINTS)
@pytest.mark.parametrize("value", VALID_REFRESH)
def test_refresh_accepts_boolean_values(client, path, value):
    response = client.get(f"{path}?refresh={value}", headers=ENGINEER)

    assert response.status_code == 404, response.text


@pytest.mark.parametrize("path", REFRESH_ENDPOINTS)
@pytest.mark.parametrize("value", INVALID_REFRESH)
def test_refresh_rejects_non_boolean_values(client, path, value):
    response = client.get(f"{path}?refresh={value}", headers=ENGINEER)

    _assert_validation_error(response, "refresh", "bool_parsing")


@pytest.mark.parametrize("path", REFRESH_ENDPOINTS)
def test_refresh_is_documented_as_optional_boolean(client, path):
    template = next(
        route.path
        for route in app.routes
        if isinstance(route, APIRoute) and "GET" in route.methods and route.path_regex.match(path)
    )
    operation = app.openapi()["paths"][template]["get"]
    refresh = next(p for p in operation["parameters"] if p["name"] == "refresh")

    assert refresh["in"] == "query"
    assert refresh["required"] is False
    assert refresh["schema"]["type"] == "boolean"
    assert refresh["schema"]["default"] is False


def _returns_list(route: APIRoute) -> bool:
    return typing.get_origin(route.response_model) in (list, typing.List)


def test_wallet_list_endpoints_declare_bounded_pagination():
    """Any wallets endpoint returning a collection must bound its page size."""
    operations = app.openapi()["paths"]
    for route in app.routes:
        if not (isinstance(route, APIRoute) and route.path.startswith(WALLETS) and "GET" in route.methods):
            continue
        if not _returns_list(route):
            continue
        params = {p["name"]: p for p in operations[route.path]["get"].get("parameters", [])}
        assert "limit" in params, f"GET {route.path} returns a list but has no limit parameter"
        assert params["limit"]["schema"].get("minimum") == 1, f"GET {route.path} limit has no minimum of 1"
        assert "maximum" in params["limit"]["schema"], f"GET {route.path} limit has no maximum"
        if "offset" in params:
            assert params["offset"]["schema"].get("minimum") == 0, f"GET {route.path} offset may be negative"
