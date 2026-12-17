"""Edge-case tests for latency_middleware (#1260) and deprecation_middleware (#1261)."""
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.middleware import latency
from app.middleware.deprecation import DeprecationHeaderMiddleware


def _client(middleware):
    app = FastAPI()
    app.add_middleware(middleware)

    @app.get("/api/v0/items")
    @app.get("/api/v0x")
    @app.get("/api/v1/items")
    async def items():
        return {"ok": True}

    return TestClient(app)


def _patch_latency(monkeypatch, elapsed_seconds):
    ticks = iter([0.0, elapsed_seconds])
    monkeypatch.setattr(latency, "time", SimpleNamespace(perf_counter=lambda: next(ticks)))
    fake_logger = MagicMock()
    monkeypatch.setattr(latency, "logger", fake_logger)
    return fake_logger


def test_fast_request_logged_as_info(monkeypatch):
    fake_logger = _patch_latency(monkeypatch, 0.1)
    assert _client(latency.LatencyLoggingMiddleware).get("/api/v1/items").status_code == 200
    fake_logger.info.assert_called_once()
    assert fake_logger.info.call_args.kwargs["process_time_ms"] == 100.0
    fake_logger.warning.assert_not_called()


def test_slow_request_logged_as_warning(monkeypatch):
    fake_logger = _patch_latency(monkeypatch, 0.75)
    _client(latency.LatencyLoggingMiddleware).get("/api/v1/items")
    fake_logger.warning.assert_called_once()
    fake_logger.info.assert_not_called()


def test_legacy_v0_routes_get_deprecation_headers():
    response = _client(DeprecationHeaderMiddleware).get("/api/v0/items")
    assert response.status_code == 200
    assert response.headers["Deprecation"] == "@1735689600" and "Sunset" in response.headers


def test_non_legacy_and_lookalike_prefixes_get_no_headers():
    client = _client(DeprecationHeaderMiddleware)
    assert "Deprecation" not in client.get("/api/v1/items").headers
    assert "Deprecation" not in client.get("/api/v0x").headers
