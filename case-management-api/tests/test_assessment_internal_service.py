
import json
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.models import ApprovalRequest, CaseEvent
from app.services.assessment_internal_service import (
    AssessmentInternalService,
)


def make_service():
    db = Mock()
    return AssessmentInternalService(db), db


def test_locked_assessment_uses_sql_server_lock_hints():
    service, db = make_service()
    event_id = uuid4()

    db.execute.return_value.mappings.return_value.first.return_value = None

    result = service._get_locked_assessment(event_id)

    assert result is None
    db.execute.assert_called_once()

    statement = str(db.execute.call_args.args[0])
    parameters = db.execute.call_args.args[1]

    assert "UPDLOCK" in statement
    assert "HOLDLOCK" in statement
    assert "event_id" in statement
    assert parameters == {"event_id": str(event_id)}


def test_locked_assessment_returns_existing_record():
    service, db = make_service()

    event_id = uuid4()
    assessment_id = uuid4()

    db.execute.return_value.mappings.return_value.first.return_value = {
        "id": assessment_id
    }

    expected = SimpleNamespace(
        id=assessment_id,
        event_id=event_id,
        status="Completed",
    )

    db.get.return_value = expected

    result = service._get_locked_assessment(event_id)

    assert result is expected
    db.get.assert_called_once_with(
        service.db.get.call_args.args[0],
        assessment_id,
    )


def test_event_context_rejects_missing_event():
    service, db = make_service()

    db.query.return_value.filter.return_value.first.return_value = None

    with pytest.raises(HTTPException) as exc:
        service.get_event_context(uuid4())

    assert exc.value.status_code == 404
    assert exc.value.detail == "Assessment event not found"


def test_event_context_rejects_unexpected_event_type():
    service, db = make_service()

    event = SimpleNamespace(
        event_type="OTHER_EVENT",
        status="Published",
    )

    db.query.return_value.filter.return_value.first.return_value = event

    with pytest.raises(HTTPException) as exc:
        service.get_event_context(uuid4())

    assert exc.value.status_code == 409
    assert exc.value.detail == "Unexpected event type"


def test_event_context_rejects_unpublished_event():
    service, db = make_service()

    event = SimpleNamespace(
        event_type="CASE_ASSESSMENT_REQUESTED",
        status="Pending",
    )

    db.query.return_value.filter.return_value.first.return_value = event

    with pytest.raises(HTTPException) as exc:
        service.get_event_context(uuid4())

    assert exc.value.status_code == 409
    assert exc.value.detail == "Assessment event has not been published"


def test_create_assessment_approval_creates_pending_request():
    service, db = make_service()

    assessment = SimpleNamespace(
        id=uuid4(),
        event_id=uuid4(),
        case_id=uuid4(),
        assignment_id=9,
        agent_name="immigration-casework-assessment-agent",
        agent_version="2",
        result=json.dumps(
            {
                "recommendation": "Manual review required",
                "confidence": 0.85,
            }
        ),
    )

    actor = "worker-managed-identity"

    approval = service._create_assessment_approval(
        assessment=assessment,
        actor=actor,
    )

    assert isinstance(approval, ApprovalRequest)

    assert approval.case_id == assessment.case_id
    assert approval.assessment_event_id == assessment.event_id
    assert approval.requested_action == "ReviewCaseAssessment"
    assert approval.status == "Pending"
    assert approval.requested_by == actor

    payload = json.loads(approval.action_payload)

    assert payload["assessment_id"] == str(assessment.id)
    assert payload["assessment_event_id"] == str(assessment.event_id)
    assert payload["assessment_result"]["recommendation"] == (
        "Manual review required"
    )

    db.flush.assert_called_once()

    added_objects = [
        call.args[0]
        for call in db.add.call_args_list
    ]

    assert approval in added_objects

    assert any(
        isinstance(obj, CaseEvent)
        and obj.event_type == "APPROVAL_REQUESTED"
        for obj in added_objects
    )

def test_save_result_creates_assessment_and_pending_approval():
    from app.models import CaseAssessment
    from app.schemas.assessment import AssessmentResultRequest

    service, db = make_service()

    event_id = uuid4()
    case_id = uuid4()
    assignment_id = 9

    service.get_event_context = Mock(
        return_value={
            "case": {
                "case_id": str(case_id),
            },
            "assignment": {
                "assignment_id": assignment_id,
            },
        }
    )

    service._get_locked_assessment = Mock(return_value=None)

    db.flush.side_effect = [
        None,
        None,
    ]

    def assign_approval_id():
        for call in db.add.call_args_list:
            obj = call.args[0]
            if isinstance(obj, ApprovalRequest) and obj.id is None:
                obj.id = uuid4()

    db.flush.side_effect = lambda: assign_approval_id()

    request = AssessmentResultRequest(
        event_id=event_id,
        case_id=case_id,
        assignment_id=assignment_id,
        result={
            "recommendation": "Manual review required",
            "confidence": 0.85,
        },
        agent_name="immigration-casework-assessment-agent",
        agent_version="2",
    )

    result = service.save_result(
        request=request,
        actor="worker-managed-identity",
    )

    assert result["status"] == "Completed"
    assert result["approval_status"] == "Pending"
    assert result["duplicate"] is False
    assert result["assessment_id"]
    assert result["approval_request_id"]

    added_objects = [
        call.args[0]
        for call in db.add.call_args_list
    ]

    assessment = next(
        obj for obj in added_objects
        if isinstance(obj, CaseAssessment)
    )

    approval = next(
        obj for obj in added_objects
        if isinstance(obj, ApprovalRequest)
    )

    assert assessment.status == "Completed"
    assert approval.status == "Pending"
    assert approval.case_id == case_id
    assert approval.assessment_event_id == event_id

    assert any(
        isinstance(obj, CaseEvent)
        and obj.event_type == "CASE_ASSESSMENT_COMPLETED"
        for obj in added_objects
    )

    assert any(
        isinstance(obj, CaseEvent)
        and obj.event_type == "APPROVAL_REQUESTED"
        for obj in added_objects
    )

    db.commit.assert_called_once()
    db.rollback.assert_not_called()

def test_save_result_duplicate_does_not_create_second_approval():
    from app.schemas.assessment import AssessmentResultRequest

    service, db = make_service()

    event_id = uuid4()
    case_id = uuid4()
    assessment_id = uuid4()
    approval_id = uuid4()

    existing_assessment = SimpleNamespace(
        id=assessment_id,
        event_id=event_id,
        case_id=case_id,
        status="Completed",
    )

    existing_approval = SimpleNamespace(
        id=approval_id,
        status="Pending",
    )

    service.get_event_context = Mock(
        return_value={
            "case": {"case_id": str(case_id)},
            "assignment": {"assignment_id": 9},
        }
    )

    service._get_locked_assessment = Mock(
        return_value=existing_assessment
    )

    service._create_assessment_approval = Mock()
    db.query.return_value.filter.return_value.first.return_value = (
        existing_approval
    )

    request = AssessmentResultRequest(
        event_id=event_id,
        case_id=case_id,
        assignment_id=9,
        result={"recommendation": "Manual review required"},
        agent_name="immigration-casework-assessment-agent",
        agent_version="2",
    )

    result = service.save_result(
        request=request,
        actor="worker-managed-identity",
    )

    assert result == {
        "assessment_id": str(assessment_id),
        "status": "Completed",
        "approval_request_id": str(approval_id),
        "approval_status": "Pending",
        "duplicate": True,
    }

    service._create_assessment_approval.assert_not_called()
    db.add.assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_called_once()

