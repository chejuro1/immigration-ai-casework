
import logging
import uuid
from pathlib import Path
from io import BytesIO

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    UploadFile,
)
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Case, Document, CaseEvent
from app.services.blob_storage_service import BlobStorageService
from app.core.security import CurrentUser, get_current_user
from app.services.authorization_service import authorize_case_access

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Documents"])

MAX_FILE_SIZE = 10 * 1024 * 1024

ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "image/jpeg",
    "image/png",
}


@router.post("/cases/{case_id}/documents/upload")
async def upload_case_document(
    case_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    try:
        # 1. Verify that the user is authorized for the case.
        case = authorize_case_access(
            db=db,
            case_number=case_id,
            current_user=current_user,
        )

        # 2. Validate the uploaded file.
        if not file.filename:
            raise HTTPException(
                status_code=400,
                detail="Filename is required",
            )

        content_type = file.content_type or ""

        if content_type not in ALLOWED_CONTENT_TYPES:
            raise HTTPException(
                status_code=415,
                detail="Unsupported document type",
            )

        file_content = await file.read(MAX_FILE_SIZE + 1)

        if len(file_content) > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=413,
                detail="File exceeds the 10 MB limit",
            )

        safe_filename = Path(file.filename).name

        document_id = str(uuid.uuid4())
        blob_name = f"{case_id}/{document_id}/{safe_filename}"

        storage = BlobStorageService()
        blob_uploaded = False

        try:
            # 3. Upload document to Azure Blob Storage.
            storage.upload_document(
                blob_name=blob_name,
                file_content=file_content,
                content_type=content_type,
            )

            blob_uploaded = True

            # 4. Save document metadata in Azure SQL.
            document = Document(
                case_id=case.id,
                file_name=safe_filename,
                blob_name=blob_name,
                content_type=content_type,
                file_size=len(file_content),
                document_status="Uploaded",
            )

            db.add(document)

            # 5. Record the audit event.
            event = CaseEvent(
                case_id=case.id,
                event_type="CASE_DOCUMENT_UPLOADED",
                description=(
                    f"Document {document_id} uploaded "
                    f"to case {case_id}."
                ),
                actor=current_user.user_id,
            )

            db.add(event)

            db.commit()
            db.refresh(document)

            return {
                "message": "Document uploaded successfully",
                "document_id": str(document.id),
                "case_id": case.case_number,
                "file_name": document.file_name,
                "content_type": document.content_type,
                "file_size": document.file_size,
                "uploaded_at": document.uploaded_at,
            }

        except Exception:
            db.rollback()

            logger.exception(
                "Document upload or SQL persistence failed"
            )

            if blob_uploaded:
                try:
                    storage.delete_document(blob_name)
                except Exception:
                    logger.exception(
                        "Failed to delete uploaded blob during rollback"
                    )

            raise HTTPException(
                status_code=500,
                detail="Document upload failed",
            )

    except HTTPException:
        raise

    except Exception:
        logger.exception("Unexpected document upload error")

        raise HTTPException(
            status_code=500,
            detail="Document upload failed",
        )

    finally:
        await file.close()


@router.get(
    "/cases/{case_id}/documents/{document_id}/download"
)
def download_case_document(
    case_id: str,
    document_id: str,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    # 1. Validate document UUID.
    try:
        document_uuid = uuid.UUID(document_id)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid document ID",
        )

    # 2. Verify user is authorized for the case.
    authorize_case_access(
        db=db,
        case_number=case_id,
        current_user=current_user,
    )

    # 3. Find the document in SQL.
    document = (
        db.query(Document)
        .join(Case, Document.case_id == Case.id)
        .filter(
            Case.case_number == case_id,
            Document.id == document_uuid,
        )
        .first()
    )

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found",
        )

    # 4. Download the file from Blob Storage.
    storage = BlobStorageService()

    try:
        file_content = storage.download_document(
            document.blob_name
        )

    except Exception:
        logger.exception(
            "Unable to retrieve document from Blob Storage"
        )

        raise HTTPException(
            status_code=502,
            detail="Unable to retrieve document from storage",
        )

    # 5. Return the file.
    return StreamingResponse(
        BytesIO(file_content),
        media_type=(
            document.content_type or "application/octet-stream"
        ),
        headers={
            "Content-Disposition": (
                f'attachment; filename="{document.file_name}"'
            )
        },
    )
