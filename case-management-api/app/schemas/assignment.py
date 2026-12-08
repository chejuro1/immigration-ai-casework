from datetime import datetime

from pydantic import BaseModel, Field


class AssignmentCreate(BaseModel):
    user_id: str = Field(
        min_length=1,
        max_length=100,
        description="Microsoft Entra user object ID",
    )


class AssignmentResponse(BaseModel):
    case_id: str
    user_id: str
    assigned_by: str
    assigned_at: datetime
