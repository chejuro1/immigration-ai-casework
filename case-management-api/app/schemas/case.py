
from datetime import datetime
from pydantic import BaseModel, ConfigDict


class CaseSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    case_id: str
    applicant_name: str
    application_type: str
    status: str
    documents_count: int


class CaseDetail(CaseSummary):
    created_at: datetime
    updated_at: datetime


class CaseDocument(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: str
    case_id: str
    file_name: str
    document_type: str | None = None
    content_type: str | None = None
    uploaded_at: datetime
