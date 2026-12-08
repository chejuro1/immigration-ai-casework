from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Case, CaseUserAssignment
from app.core.security import CurrentUser


def authorize_case_access(
    db: Session,
    case_number: str,
    current_user: CurrentUser,
):
    # Find the requested case.
    case = (
        db.query(Case)
        .filter(Case.case_number == case_number)
        .first()
    )

    if case is None:
        raise HTTPException(
            status_code=404,
            detail="Case not found",
        )

    # Administrators can access all cases.
    if "Administrator" in current_user.roles:
        return case

    # Only assigned case workers and viewers can proceed.
    if not (
        "CaseWorker" in current_user.roles
        or "Viewer" in current_user.roles
    ):
        raise HTTPException(
            status_code=403,
            detail="Insufficient application role",
        )

    # Check the user's individual case assignment.
    assignment = (
        db.query(CaseUserAssignment)
        .filter(
            CaseUserAssignment.case_id == case.id,
            CaseUserAssignment.user_id == current_user.user_id,
        )
        .first()
    )

    if assignment is None:
        raise HTTPException(
            status_code=403,
            detail="You are not assigned to this case",
        )

    return case
