from sqlalchemy.orm import Session

from app.models import CaseEvent
from app.repositories.assignment_repository import AssignmentRepository


class AssignmentService:

    def __init__(self, db: Session):
        self.db = db
        self.repository = AssignmentRepository(db)

    def assign_user(
        self,
        case_number: str,
        user_id: str,
        assigned_by: str,
    ):
        case = self.repository.get_case(case_number)

        if case is None:
            raise ValueError("Case not found")

        existing = self.repository.get_assignment(
            case.id,
            user_id,
        )

        if existing:
            raise ValueError("User is already assigned to this case")

        assignment = self.repository.create_assignment(
            case_id=case.id,
            user_id=user_id,
            assigned_by=assigned_by,
        )

        self.db.add(
            CaseEvent(
                case_id=case.id,
                event_type="CASE_USER_ASSIGNED",
                description=(
                    f"User {user_id} assigned to case "
                    f"{case_number} by administrator {assigned_by}."
                ),
            )
        )

        self.db.commit()
        self.db.refresh(assignment)

        return assignment

    def list_assignments(self, case_number: str):
        case = self.repository.get_case(case_number)

        if case is None:
            raise ValueError("Case not found")

        return (
            case.case_user_assignments
            if hasattr(case, "case_user_assignments")
            else self.repository.get_assignments(case.id)
        )

    def revoke_user(
        self,
        case_number: str,
        user_id: str,
        revoked_by: str,
    ):
        case = self.repository.get_case(case_number)

        if case is None:
            raise ValueError("Case not found")

        assignment = self.repository.get_assignment(
            case.id,
            user_id,
        )

        if assignment is None:
            raise ValueError("Assignment not found")

        self.repository.delete_assignment(assignment)

        self.db.add(
            CaseEvent(
                case_id=case.id,
                event_type="CASE_USER_ACCESS_REVOKED",
                description=(
                    f"Access for user {user_id} to case "
                    f"{case_number} revoked by administrator "
                    f"{revoked_by}."
                ),
            )
        )

        self.db.commit()

        return True
