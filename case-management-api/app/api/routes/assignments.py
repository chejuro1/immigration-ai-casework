from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Response,
    status,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import require_administrator
from app.core.security import CurrentUser
from app.schemas.assignment import (
    AssignmentCreate,
    AssignmentResponse,
)
from app.services.assignment_service import AssignmentService


router = APIRouter(
    prefix="/cases",
    tags=["Case Assignments"],
)


@router.post(
    "/{case_id}/assignments",
    response_model=AssignmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def assign_user(
    case_id: str,
    payload: AssignmentCreate,
    db: Session = Depends(get_db),
    admin: CurrentUser = Depends(require_administrator),
):
    service = AssignmentService(db)

    try:
        assignment = service.assign_user(
            case_number=case_id,
            user_id=payload.user_id,
            assigned_by=admin.user_id,
        )

        return {
            "case_id": case_id,
            "user_id": assignment.user_id,
            "assigned_by": assignment.assigned_by,
            "assigned_at": assignment.assigned_at,
        }

    except ValueError as exc:
        db.rollback()

        message = str(exc)

        if message == "Case not found":
            raise HTTPException(status_code=404, detail=message)

        raise HTTPException(status_code=409, detail=message)

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Assignment already exists",
        )

    except Exception:
        db.rollback()
        raise


@router.get(
    "/{case_id}/assignments",
    response_model=list[AssignmentResponse],
)
def list_assignments(
    case_id: str,
    db: Session = Depends(get_db),
    admin: CurrentUser = Depends(require_administrator),
):
    service = AssignmentService(db)

    try:
        assignments = service.list_assignments(case_id)

        return [
            {
                "case_id": case_id,
                "user_id": item.user_id,
                "assigned_by": item.assigned_by,
                "assigned_at": item.assigned_at,
            }
            for item in assignments
        ]

    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.delete(
    "/{case_id}/assignments/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def revoke_assignment(
    case_id: str,
    user_id: str,
    db: Session = Depends(get_db),
    admin: CurrentUser = Depends(require_administrator),
):
    service = AssignmentService(db)

    try:
        service.revoke_user(
            case_number=case_id,
            user_id=user_id,
            revoked_by=admin.user_id,
        )

        return Response(status_code=status.HTTP_204_NO_CONTENT)

    except ValueError as exc:
        db.rollback()

        message = str(exc)

        if message == "Case not found":
            raise HTTPException(status_code=404, detail=message)

        raise HTTPException(status_code=404, detail=message)

    except Exception:
        db.rollback()
        raise
