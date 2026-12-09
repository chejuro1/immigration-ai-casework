from uuid import UUID

from sqlalchemy.orm import Session

from app.models import ApprovalRequest


class ApprovalRepository:

    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        case_id: UUID,
        requested_action: str,
        action_payload: str,
        justification: str | None,
        requested_by: str,
    ) -> ApprovalRequest:

        approval = ApprovalRequest(
            case_id=case_id,
            requested_action=requested_action,
            action_payload=action_payload,
            justification=justification,
            requested_by=requested_by,
            status="Pending",
        )

        self.db.add(approval)
        self.db.commit()
        self.db.refresh(approval)

        return approval

    def get_by_id(self, approval_id: UUID) -> ApprovalRequest | None:
        return (
            self.db.query(ApprovalRequest)
            .filter(ApprovalRequest.id == approval_id)
            .first()
        )

    def decide_pending(
        self,
        approval_id: UUID,
        decision: str,
        decided_by: str,
        decision_comment: str | None = None,
    ) -> ApprovalRequest | None:

        from datetime import datetime

        result = (
            self.db.query(ApprovalRequest)
            .filter(
                ApprovalRequest.id == approval_id,
                ApprovalRequest.status == "Pending",
            )
            .update(
                {
                    ApprovalRequest.status: decision,
                    ApprovalRequest.decided_by: decided_by,
                    ApprovalRequest.decision_comment: decision_comment,
                    ApprovalRequest.decided_at: datetime.utcnow(),
                },
                synchronize_session=False,
            )
        )

        if result != 1:
            self.db.rollback()
            return None

        self.db.flush()

        return self.get_by_id(approval_id)