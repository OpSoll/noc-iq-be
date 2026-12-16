from datetime import datetime

from fastapi.testclient import TestClient


def test_v2_health_contract(client: TestClient) -> None:
    response = client.get("/api/v2/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["version"] == "v2"
    assert payload["timestamp"]
    datetime.fromisoformat(payload["timestamp"])