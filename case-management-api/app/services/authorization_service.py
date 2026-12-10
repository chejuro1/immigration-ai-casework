
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Case, CaseUserAssignment
from app.core.security import CurrentUser


def authorize_case_access(
    db: Session,
    case_number: str,
    current_user: CurrentUser,
    additional_roles: tuple[str, ...] = (),
):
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

    # Foundry managed identity:
    # Allow access only when the calling operation explicitly
    # permits ApprovalRequesterAgent.
    # This bypasses human case assignment for approval requests only.
    if (
        "ApprovalRequesterAgent" in current_user.roles
        and "ApprovalRequesterAgent" in additional_roles
    ):
        return case

    # Human users must have an authorized role.
    allowed_roles = {
        "CaseWorker",
        "Viewer",
        *additional_roles,
    }

    if not allowed_roles.intersection(current_user.roles):
        raise HTTPException(
            status_code=403,
            detail="Insufficient application role",
        )

    # Human users must be assigned to the case.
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
