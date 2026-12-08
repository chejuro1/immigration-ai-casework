from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_get_case():
    response = client.get("/cases/IMM-1001")

    assert response.status_code == 200
    assert response.json()["case_id"] == "IMM-1001"


def test_case_not_found():
    response = client.get("/cases/IMM-9999")

    assert response.status_code == 404
