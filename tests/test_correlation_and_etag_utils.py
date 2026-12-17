"""Edge-case tests for correlation_utils (#1256) and etag_utils (#1257)."""
from types import SimpleNamespace

from fastapi import Response

from app.utils.correlation import (
    get_correlation_id,
    get_or_generate_correlation_id,
    reset_correlation_id,
    set_correlation_id,
)
from app.utils.etag import apply_etag, compute_etag


def test_set_and_reset_restore_previous_value():
    before = get_correlation_id()
    token = set_correlation_id("abc")
    assert get_correlation_id() == "abc"
    reset_correlation_id(token)
    assert get_correlation_id() == before


def test_get_or_generate_reuses_existing_id():
    token = set_correlation_id("fixed")
    try:
        assert get_or_generate_correlation_id() == "fixed"
    finally:
        reset_correlation_id(token)


def test_get_or_generate_creates_and_stores_new_id():
    token = set_correlation_id(None)
    try:
        generated = get_or_generate_correlation_id()
        assert len(generated) == 36 and get_correlation_id() == generated
    finally:
        reset_correlation_id(token)


def test_compute_etag_is_order_independent_and_quoted():
    assert compute_etag({"a": 1, "b": 2}) == compute_etag({"b": 2, "a": 1})
    assert compute_etag({"a": 1}) != compute_etag({"a": 2})
    assert compute_etag([]).startswith('"') and compute_etag([]).endswith('"')


def _request(if_none_match=None):
    headers = {"If-None-Match": if_none_match} if if_none_match else {}
    return SimpleNamespace(headers=headers)


def test_apply_etag_returns_payload_and_sets_headers():
    response = Response()
    assert apply_etag(response, _request(), {"x": 1}) == {"x": 1}
    assert response.headers["ETag"] == compute_etag({"x": 1})
    assert response.headers["Cache-Control"] == "no-cache"


def test_apply_etag_matching_tag_gives_304_and_stale_tag_does_not():
    payload = {"x": 1}
    response = Response()
    assert apply_etag(response, _request(compute_etag(payload)), payload) is None
    assert response.status_code == 304
    other = Response()
    assert apply_etag(other, _request('"stale"'), payload) == payload and other.status_code == 200
