"""Edge-case tests for exporter_utils (#1258) and correlation_middleware (#1259)."""
import pytest
from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from fastapi.testclient import TestClient

from app.middleware.correlation import CorrelationMiddleware
from app.utils.correlation import get_correlation_id
from app.utils.exporter import resolve_export_columns


def test_resolve_columns_none_means_all_and_strips_whitespace():
    assert resolve_export_columns(None) is None
    assert resolve_export_columns([" id ", "status"]) == ["id", "status"]


@pytest.mark.parametrize("columns", [[], ["id", "  "], ["id", "nope"]])
def test_resolve_columns_rejects_empty_blank_and_unknown(columns):
    with pytest.raises(ValueError):
        resolve_export_columns(columns)


def _client():
    app = FastAPI()
    app.add_middleware(CorrelationMiddleware)

    @app.get("/ping")
    async def ping():
        return PlainTextResponse(get_correlation_id() or "none")

    @app.get("/boom")
    async def boom():
        raise RuntimeError("boom")

    return TestClient(app, raise_server_exceptions=False)


def test_middleware_echoes_incoming_correlation_id():
    response = _client().get("/ping", headers={"X-Correlation-ID": "cid-123"})
    assert response.headers["X-Correlation-ID"] == "cid-123"
    assert response.text == "cid-123"


def test_middleware_generates_id_when_missing():
    response = _client().get("/ping")
    generated = response.headers["X-Correlation-ID"]
    assert len(generated) == 36 and response.text == generated


def test_middleware_failure_returns_500_and_leaves_caller_context_untouched():
    before = get_correlation_id()
    assert _client().get("/boom").status_code == 500
    assert get_correlation_id() == before
