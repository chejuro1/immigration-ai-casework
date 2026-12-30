from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException

import app.services.approval_service as approval_module
from app.services.approval_service import ApprovalService


def make_user(user_id="requester-1", roles=None):
    return SimpleNamespace(
        user_id=user_id,
        roles=roles or [],
    )


def make_approval(requested_by="requester-1", status="Pending"):
    case_id = uuid4()
    return SimpleNamespace(
        id=uuid4(),
        case_id=case_id,
        case=SimpleNamespace(case_number="IMM-1001"),
        requested_by=requested_by,
        status=status,
    )


def make_service():
    db = Mock()
    service = ApprovalService(db)
    service.repository = Mock()
    return service, db


def test_request_approval_rejects_unauthorized_role(monkeypatch):
    service, _ = make_service()
    user = make_user(roles=["Viewer"])

    authorize = Mock()
    monkeypatch.setattr(
        approval_module, "authorize_case_access", authorize
    )

    with pytest.raises(HTTPException) as exc:
        service.request_approval(
            "IMM-1001",
            "DOCUMENT_REVIEW",
            '{"action":"review"}',
            None,
            user,
        )

    assert exc.value.status_code == 403
    service.repository.create.assert_not_called()
    authorize.assert_not_called()


def test_request_approval_accepts_agent_role(monkeypatch):
    service, _ = make_service()
    user = make_user(
        user_id="agent-1",
        roles=["ApprovalRequesterAgent"],
    )
    case = SimpleNamespace(id=uuid4())

    monkeypatch.setattr(
        approval_module,
        "authorize_case_access",
        Mock(return_value=case),
    )

    expected = SimpleNamespace(status="Pending")
    service.repository.create.return_value = expected

    result = service.request_approval(
        "IMM-1001",
        "DOCUMENT_REVIEW",
        '{"action":"review"}',
        "Human review required",
        user,
    )

    assert result is expected
    service.repository.create.assert_called_once_with(
        case_id=case.id,
        requested_action="DOCUMENT_REVIEW",
        action_payload='{"action":"review"}',
        justification="Human review required",
        requested_by="agent-1",
    )


def test_get_approval_not_found():
    service, _ = make_service()
    service.repository.get_by_id.return_value = None

    with pytest.raises(HTTPException) as exc:
        service.get_approval(
            uuid4(),
            make_user(roles=["ApprovalApprover"]),
        )

    assert exc.value.status_code == 404


def test_decision_requires_approver_role():
    service, _ = make_service()

    # The worker identity has no ApprovalApprover role.
    worker_user = make_user(
        user_id="worker-managed-identity",
        roles=["OutboxPublisher", "CaseAssessmentWorker"],
    )

    with pytest.raises(HTTPException) as exc:
        service.decide_approval(
            uuid4(),
            "Approved",
            "Reviewed",
            worker_user,
        )

    assert exc.value.status_code == 403
    service.repository.get_by_id.assert_not_called()


def test_self_approval_is_rejected(monkeypatch):
    service, _ = make_service()
    approval = make_approval(requested_by="user-1")
    service.repository.get_by_id.return_value = approval

    monkeypatch.setattr(
        approval_module, "authorize_case_access", Mock()
    )

    with pytest.raises(HTTPException) as exc:
        service.decide_approval(
            approval.id,
            "Approved",
            "Reviewed",
            make_user(
                user_id="user-1",
                roles=["ApprovalApprover"],
            ),
        )

    assert exc.value.status_code == 403
    assert exc.value.detail == "You cannot approve your own request"
    service.repository.decide_pending.assert_not_called()


def test_already_decided_approval_is_rejected(monkeypatch):
    service, _ = make_service()
    approval = make_approval(
        requested_by="requester-1",
        status="Approved",
    )
    service.repository.get_by_id.return_value = approval

    monkeypatch.setattr(
        approval_module, "authorize_case_access", Mock()
    )

    with pytest.raises(HTTPException) as exc:
        service.decide_approval(
            approval.id,
            "Rejected",
            "Second decision",
            make_user(
                user_id="approver-1",
                roles=["ApprovalApprover"],
            ),
        )

    assert exc.value.status_code == 409
    service.repository.decide_pending.assert_not_called()


def test_concurrent_decision_returns_conflict(monkeypatch):
    service, _ = make_service()
    approval = make_approval()

    service.repository.get_by_id.return_value = approval

    # Another approver already changed the Pending record.
    service.repository.decide_pending.return_value = None

    monkeypatch.setattr(
        approval_module, "authorize_case_access", Mock()
    )

    with pytest.raises(HTTPException) as exc:
        service.decide_approval(
            approval.id,
            "Approved",
            "Concurrent decision",
            make_user(
                user_id="approver-2",
                roles=["ApprovalApprover"],
            ),
        )

    assert exc.value.status_code == 409
    assert exc.value.detail == "Approval request was already decided"

    service.repository.decide_pending.assert_called_once()
    service.repository.get_by_id.assert_called_once_with(approval.id)


def test_successful_decision_records_audit_event(monkeypatch):
    service, db = make_service()
    approval = make_approval()
    updated = SimpleNamespace(status="Approved")

    service.repository.get_by_id.return_value = approval
    service.repository.decide_pending.return_value = updated

    monkeypatch.setattr(
        approval_module, "authorize_case_access", Mock()
    )

    user = make_user(
        user_id="approver-1",
        roles=["ApprovalApprover"],
    )

    result = service.decide_approval(
        approval.id,
        "Approved",
        "Documents reviewed",
        user,
    )

    assert result is updated

    service.repository.decide_pending.assert_called_once_with(
        approval_id=approval.id,
        decision="Approved",
        decided_by="approver-1",
        decision_comment="Documents reviewed",
    )

    event = db.add.call_args.args[0]
    assert event.event_type == "APPROVAL_APPROVED"
    assert event.actor == "approver-1"
    assert event.event_data == "Documents reviewed"

    db.commit.assert_called_once()
    db.refresh.assert_called_once_with(updated)


def test_rejected_decision_records_rejection_audit_event(monkeypatch):
    service, db = make_service()
    approval = make_approval()
    updated = SimpleNamespace(status="Rejected")

    service.repository.get_by_id.return_value = approval
    service.repository.decide_pending.return_value = updated

    monkeypatch.setattr(
        approval_module, "authorize_case_access", Mock()
    )

    user = make_user(
        user_id="approver-1",
        roles=["ApprovalApprover"],
    )

    result = service.decide_approval(
        approval.id,
        "Rejected",
        "Insufficient supporting evidence",
        user,
    )

    assert result is updated

    event = db.add.call_args.args[0]
    assert event.event_type == "APPROVAL_REJECTED"
    assert event.actor == "approver-1"
    assert event.event_data == "Insufficient supporting evidence"

    service.repository.decide_pending.assert_called_once_with(
        approval_id=approval.id,
        decision="Rejected",
        decided_by="approver-1",
        decision_comment="Insufficient supporting evidence",
    )

    db.commit.assert_called_once()
    db.refresh.assert_called_once_with(updated)


def test_audit_failure_rolls_back_decision(monkeypatch):
    service, db = make_service()
    approval = make_approval()
    updated = SimpleNamespace(status="Approved")

    service.repository.get_by_id.return_value = approval
    service.repository.decide_pending.return_value = updated
    db.commit.side_effect = RuntimeError("Audit persistence failed")

    monkeypatch.setattr(
        approval_module, "authorize_case_access", Mock()
    )

    with pytest.raises(RuntimeError, match="Audit persistence failed"):
        service.decide_approval(
            approval.id,
            "Approved",
            "Documents reviewed",
            make_user(
                user_id="approver-1",
                roles=["ApprovalApprover"],
            ),
        )

    db.rollback.assert_called_once()
