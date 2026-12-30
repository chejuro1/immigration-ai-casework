from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ApprovalRequestCreate(BaseModel):
    case_number: str = Field(min_length=1, max_length=100)
    requested_action: str = Field(min_length=1, max_length=100)
    action_payload: str = Field(min_length=1)
    justification: str | None = None


class ApprovalRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    case_id: UUID
    assessment_event_id: UUID | None
    requested_action: str
    action_payload: str
    justification: str | None
    requested_by: str
    status: str
    decided_by: str | None
    decision_comment: str | None
    created_at: datetime
    decided_at: datetime | None


class ApprovalDecision(BaseModel):
    decision: str = Field(pattern="^(Approved|Rejected)$")
    decision_comment: str | None = None
