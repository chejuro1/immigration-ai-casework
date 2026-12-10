
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.database import get_db
from app.core.security import get_current_user
from app.api.routes.cases import get_case_service


@pytest.fixture
def client(monkeypatch):
    app.dependency_overrides[get_db] = lambda: object()
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        user_id="test-user",
        roles=["Administrator"],
    )

    # These API unit tests do not exercise database authorization.
    import app.api.routes.cases as cases_route
    monkeypatch.setattr(
        cases_route,
        "authorize_case_access",
        lambda **kwargs: None,
    )

    yield TestClient(app)

    app.dependency_overrides.clear()


def test_health_endpoint(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_get_case(client):
    service = Mock()
    service.get_case.return_value = {
        "case_id": "IMM-1001",
        "applicant_name": "John Doe",
        "application_type": "Permanent Residence",
        "status": "Submitted",
        "documents_count": 3,
    }

    app.dependency_overrides[get_case_service] = lambda: service

    response = client.get("/cases/IMM-1001")

    assert response.status_code == 200
    assert response.json()["case_id"] == "IMM-1001"
    service.get_case.assert_called_once_with("IMM-1001")


def test_case_not_found(client):
    service = Mock()
    service.get_case.return_value = None

    app.dependency_overrides[get_case_service] = lambda: service

    response = client.get("/cases/IMM-9999")

    assert response.status_code == 404
