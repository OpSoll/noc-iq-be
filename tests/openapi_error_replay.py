"""Shared helpers for tests that replay documented OpenAPI error examples."""

from app.main import app


def documented_examples(path: str, method: str):
    """Yield ``(status, example_key, example_value)`` documented for an operation."""
    operation = app.openapi()["paths"][path][method]
    for status, response in operation["responses"].items():
        examples = response.get("content", {}).get("application/json", {}).get("examples", {})
        for key, example in examples.items():
            yield int(status), key, example["value"]


def assert_matches_documented_error(response, documented: dict) -> None:
    """Compare a live error body with its documented example.

    ``correlation_id`` is unique per request, so it is checked for presence and
    consistency with the ``X-Correlation-ID`` header; everything else must match
    the documented example exactly.
    """
    actual = dict(response.json())
    expected = dict(documented)
    assert "correlation_id" in expected, "documented example is missing correlation_id"
    assert "correlation_id" in actual, "live error body is missing correlation_id"
    expected.pop("correlation_id")
    live_correlation_id = actual.pop("correlation_id")
    assert isinstance(live_correlation_id, str) and live_correlation_id
    assert response.headers.get("X-Correlation-ID") == live_correlation_id
    assert actual == expected
