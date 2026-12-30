
from uuid import UUID
from io import BytesIO
from urllib.parse import quote

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import CurrentUser
from app.core.permissions import require_case_assessment_worker

from app.schemas.assessment import (
    AssessmentResultRequest,
    AssessmentFailureRequest,
)

from app.services.assessment_internal_service import (
    AssessmentInternalService,
)


router = APIRouter(
    prefix="/internal/assessment",
    tags=["Internal Assessment"],
)


def get_worker(
    current_user: CurrentUser = Depends(
        require_case_assessment_worker
    ),
) -> CurrentUser:
    return current_user


# ---------------------------------------------------------
# Retrieve assessment event and case context
# ---------------------------------------------------------

@router.get("/events/{event_id}")
def get_assessment_event(
    event_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_worker),
):
    service = AssessmentInternalService(db)

    return service.get_event_context(event_id)


# ---------------------------------------------------------
# Download a document authorized by an assessment event
# ---------------------------------------------------------

@router.get(
    "/events/{event_id}/cases/{case_id}/documents/{document_id}"
)
def download_assessment_document(
    event_id: UUID,
    case_id: UUID,
    document_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_worker),
):
    service = AssessmentInternalService(db)

    content, document = service.get_document_content(
        event_id=event_id,
        case_id=case_id,
        document_id=document_id,
    )

    safe_filename = quote(
        document.file_name,
        safe="",
    )

    return StreamingResponse(
        BytesIO(content),
        media_type=(
            document.content_type
            or "application/octet-stream"
        ),
        headers={
            "Content-Disposition": (
                f"attachment; filename*=UTF-8''{safe_filename}"
            )
        },
    )


# ---------------------------------------------------------
# Persist completed assessment result
# ---------------------------------------------------------

@router.post("/results")
def save_assessment_result(
    request: AssessmentResultRequest,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_worker),
):
    return AssessmentInternalService(db).save_result(
        request=request,
        actor=current_user.user_id,
    )


# ---------------------------------------------------------
# Record assessment failure
# ---------------------------------------------------------

@router.post("/events/{event_id}/failed")
def record_assessment_failure(
    event_id: UUID,
    request: AssessmentFailureRequest,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_worker),
):
    return AssessmentInternalService(db).record_failure(
        event_id=event_id,
        request=request,
        actor=current_user.user_id,
    )
