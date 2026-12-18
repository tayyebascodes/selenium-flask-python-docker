"""Unit tests for the Todo Stats Microservice."""

from unittest.mock import MagicMock, patch
import pytest
import requests

from app import create_app


@pytest.fixture
def client():
    app = create_app({"TESTING": True, "BACKEND_URL": "http://mock-backend:5000"})
    with app.test_client() as c:
        yield c


def test_liveness_endpoint(client):
    resp = client.get("/live")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["status"] == "alive"
    assert data["service"] == "stats-service"


@patch("app.requests.get")
def test_health_endpoint_healthy(mock_get, client):
    mock_resp = MagicMock(status_code=200)
    mock_get.return_value = mock_resp
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["status"] == "healthy"
    assert data["backend"] == "connected"


@patch("app.requests.get")
def test_health_endpoint_backend_down(mock_get, client):
    mock_get.side_effect = requests.ConnectionError("connection refused")
    resp = client.get("/health")
    assert resp.status_code == 503
    data = resp.get_json()
    assert data["status"] == "unhealthy"
    assert data["backend"] == "unreachable"


@patch("app.requests.get")
def test_stats_empty_todos(mock_get, client):
    mock_resp = MagicMock(status_code=200)
    mock_resp.json.return_value = []
    mock_get.return_value = mock_resp
    resp = client.get("/api/stats")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["total"] == 0
    assert data["completed"] == 0
    assert data["pending"] == 0
    assert data["completion_rate"] == 0.0


@patch("app.requests.get")
def test_stats_mixed_todos(mock_get, client):
    mock_resp = MagicMock(status_code=200)
    mock_resp.json.return_value = [
        {"id": 1, "title": "Task 1", "completed": True},
        {"id": 2, "title": "Task 2", "completed": False},
        {"id": 3, "title": "Task 3", "completed": True},
        {"id": 4, "title": "Task 4", "completed": False},
    ]
    mock_get.return_value = mock_resp
    resp = client.get("/api/stats")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["total"] == 4
    assert data["completed"] == 2
    assert data["pending"] == 2
    assert data["completion_rate"] == 50.0


@patch("app.requests.get")
def test_stats_all_completed(mock_get, client):
    mock_resp = MagicMock(status_code=200)
    mock_resp.json.return_value = [
        {"id": 1, "title": "A", "completed": True},
        {"id": 2, "title": "B", "completed": True},
    ]
    mock_get.return_value = mock_resp
    resp = client.get("/api/stats")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["completion_rate"] == 100.0
    assert data["pending"] == 0


@patch("app.requests.get")
def test_stats_backend_failure_returns_502(mock_get, client):
    mock_get.side_effect = requests.Timeout("timed out")
    resp = client.get("/api/stats")
    assert resp.status_code == 502
    assert "error" in resp.get_json()


def test_metrics_endpoint_exposed(client):
    resp = client.get("/metrics")
    assert resp.status_code == 200
    assert b"flask_http_request" in resp.data or b"python_info" in resp.data
