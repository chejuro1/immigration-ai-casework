from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.database import get_db
from app.core.security import get_current_user
from app.services.approval_service import ApprovalService


@pytest.fixture
def client():
    app.dependency_overrides[get_db] = lambda: Mock()
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        user_id="test-approver",
        roles=["Administrator", "ApprovalApprover"],
    )

    yield TestClient(app)

    app.dependency_overrides.clear()


@pytest.fixture
def approval_service(monkeypatch):
    import app.api.routes.approvals as approvals_route

    service = Mock(spec=ApprovalService)

    monkeypatch.setattr(
        approvals_route,
        "ApprovalService",
        lambda db: service,
    )

    return service


def test_create_approval_request(client, approval_service):
    approval_id = uuid4()
    assessment_event_id = uuid4()

    approval_service.request_approval.return_value = SimpleNamespace(
        id=approval_id,
        case_id=uuid4(),
        assessment_event_id=assessment_event_id,
        requested_action="ReviewCaseAssessment",
        action_payload='{"assessment_id":"test"}',
        justification="Human review required",
        requested_by="test-approver",
        status="Pending",
        decided_by=None,
        decision_comment=None,
        created_at="2026-12-29T20:00:00",
        decided_at=None,
    )

    response = client.post(
        "/approvals",
        json={
            "case_number": "IMM-1001",
            "requested_action": "ReviewCaseAssessment",
            "action_payload": '{"assessment_id":"test"}',
            "justification": "Human review required",
        },
    )

    assert response.status_code == 201
    assert response.json()["id"] == str(approval_id)
    assert response.json()["assessment_event_id"] == str(
        assessment_event_id
    )
    assert response.json()["status"] == "Pending"

    approval_service.request_approval.assert_called_once()


def test_get_approval_request(client, approval_service):
    approval_id = uuid4()
    assessment_event_id = uuid4()

    approval_service.get_approval.return_value = SimpleNamespace(
        id=approval_id,
        case_id=uuid4(),
        assessment_event_id=assessment_event_id,
        requested_action="ReviewCaseAssessment",
        action_payload='{"assessment_id":"test"}',
        justification="Human review required",
        requested_by="worker-managed-identity",
        status="Pending",
        decided_by=None,
        decision_comment=None,
        created_at="2026-12-29T20:00:00",
        decided_at=None,
    )

    response = client.get(f"/approvals/{approval_id}")

    assert response.status_code == 200
    assert response.json()["assessment_event_id"] == str(
        assessment_event_id
    )
    assert response.json()["requested_by"] == "worker-managed-identity"

    approval_service.get_approval.assert_called_once()


@pytest.mark.parametrize("decision", ["Approved", "Rejected"])
def test_decide_approval_request(client, approval_service, decision):
    approval_id = uuid4()
    assessment_event_id = uuid4()

    approval_service.decide_approval.return_value = SimpleNamespace(
        id=approval_id,
        case_id=uuid4(),
        assessment_event_id=assessment_event_id,
        requested_action="ReviewCaseAssessment",
        action_payload='{"assessment_id":"test"}',
        justification="Human review required",
        requested_by="worker-managed-identity",
        status=decision,
        decided_by="test-approver",
        decision_comment="Reviewed by human",
        created_at="2026-12-29T20:00:00",
        decided_at="2026-12-29T21:00:00",
    )

    response = client.post(
        f"/approvals/{approval_id}/decision",
        json={
            "decision": decision,
            "decision_comment": "Reviewed by human",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == decision
    assert response.json()["decided_by"] == "test-approver"

    approval_service.decide_approval.assert_called_once()
