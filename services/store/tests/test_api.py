import pytest
from fastapi.testclient import TestClient

from services.store.src.main import create_app


@pytest.mark.parametrize(("method", "url", "payload"), [
    ("POST", "/users", {"email": "demo@example.test", "hash": "clear-text"}),
    ("POST", "/users", {"email": "demo@example.test", "password": "clear-text"}),
    ("GET", "/compare?a=wrong&b=wrong", None),
    ("PATCH", "/runs/00000000-0000-0000-0000-000000000001", {"status": None}),
    ("PUT", "/cache/retrieval/test", {"value": [], "ttl": 0}),
])
def test_validation_never_echoes_secrets(
    method: str, url: str, payload: dict[str, object] | None,
) -> None:
    with TestClient(create_app()) as client:
        response = client.request(method, url, json=payload)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert "clear-text" not in response.text
