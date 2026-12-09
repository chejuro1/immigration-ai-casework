from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import CurrentUser, get_current_user
from app.schemas.approval import (
    ApprovalDecision,
    ApprovalRequestCreate,
    ApprovalRequestResponse,
)
from app.services.approval_service import ApprovalService


router = APIRouter(
    prefix="/approvals",
    tags=["Human-in-the-Loop Approvals"],
)


@router.post(
    "",
    response_model=ApprovalRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_approval_request(
    payload: ApprovalRequestCreate,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    service = ApprovalService(db)

    try:
        return service.request_approval(
            case_number=payload.case_number,
            requested_action=payload.requested_action,
            action_payload=payload.action_payload,
            justification=payload.justification,
            current_user=current_user,
        )
    except Exception:
        db.rollback()
        raise


@router.get(
    "/{approval_id}",
    response_model=ApprovalRequestResponse,
)
def get_approval_request(
    approval_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    service = ApprovalService(db)

    return service.get_approval(
        approval_id=approval_id,
        current_user=current_user,
    )


@router.post(
    "/{approval_id}/decision",
    response_model=ApprovalRequestResponse,
)
def decide_approval_request(
    approval_id: UUID,
    payload: ApprovalDecision,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    service = ApprovalService(db)

    try:
        return service.decide_approval(
            approval_id=approval_id,
            decision=payload.decision,
            decision_comment=payload.decision_comment,
            current_user=current_user,
        )
    except Exception:
        db.rollback()
        raise
