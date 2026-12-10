
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.security import CurrentUser
from app.models import CaseEvent
from app.repositories.approval_repository import ApprovalRepository
from app.services.authorization_service import authorize_case_access


class ApprovalService:

    def __init__(self, db: Session):
        self.db = db
        self.repository = ApprovalRepository(db)

    def request_approval(
        self,
        case_number: str,
        requested_action: str,
        action_payload: str,
        justification: str | None,
        current_user: CurrentUser,
    ):
        if not (
            "CaseWorker" in current_user.roles
            or "Administrator" in current_user.roles
            or "ApprovalRequesterAgent" in current_user.roles
        ):
            raise HTTPException(
                status_code=403,
                detail="Insufficient role to request approval",
            )

        case = authorize_case_access(
            self.db,
            case_number,
            current_user,
            additional_roles=("ApprovalRequesterAgent",),
        )

        return self.repository.create(
            case_id=case.id,
            requested_action=requested_action,
            action_payload=action_payload,
            justification=justification,
            requested_by=current_user.user_id,
        )

    def get_approval(
        self,
        approval_id: UUID,
        current_user: CurrentUser,
    ):
        approval = self.repository.get_by_id(approval_id)

        if approval is None:
            raise HTTPException(
                status_code=404,
                detail="Approval request not found",
            )

        authorize_case_access(
            self.db,
            approval.case.case_number,
            current_user,
            additional_roles=(
                "ApprovalApprover",
                "ApprovalRequesterAgent",
            ),
        )

        return approval

    def decide_approval(
        self,
        approval_id: UUID,
        decision: str,
        decision_comment: str | None,
        current_user: CurrentUser,
    ):
        if "ApprovalApprover" not in current_user.roles:
            raise HTTPException(
                status_code=403,
                detail="ApprovalApprover role required",
            )

        approval = self.repository.get_by_id(approval_id)

        if approval is None:
            raise HTTPException(
                status_code=404,
                detail="Approval request not found",
            )

        authorize_case_access(
            self.db,
            approval.case.case_number,
            current_user,
            additional_roles=("ApprovalApprover",),
        )

        if approval.requested_by == current_user.user_id:
            raise HTTPException(
                status_code=403,
                detail="You cannot approve your own request",
            )

        if approval.status != "Pending":
            raise HTTPException(
                status_code=409,
                detail="Approval request has already been decided",
            )

        updated = self.repository.decide_pending(
            approval_id=approval_id,
            decision=decision,
            decided_by=current_user.user_id,
            decision_comment=decision_comment,
        )

        if updated is None:
            raise HTTPException(
                status_code=409,
                detail="Approval request was already decided",
            )

        try:
            self.db.add(
                CaseEvent(
                    case_id=approval.case_id,
                    event_type=f"APPROVAL_{decision.upper()}",
                    description=(
                        f"Approval request {approval_id} was "
                        f"{decision.lower()}."
                    ),
                    actor=current_user.user_id,
                    event_data=decision_comment,
                )
            )

            self.db.commit()
            self.db.refresh(updated)

        except Exception:
            self.db.rollback()
            raise

        return updated
