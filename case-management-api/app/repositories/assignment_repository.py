from sqlalchemy.orm import Session

from app.models import Case, CaseUserAssignment


class AssignmentRepository:

    def __init__(self, db: Session):
        self.db = db

    def get_case(self, case_number: str):
        return (
            self.db.query(Case)
            .filter(Case.case_number == case_number)
            .first()
        )

    def get_assignment(self, case_id: int, user_id: str):
        return (
            self.db.query(CaseUserAssignment)
            .filter(
                CaseUserAssignment.case_id == case_id,
                CaseUserAssignment.user_id == user_id,
            )
            .first()
        )

    def get_assignments(self, case_id: int):
        return (
            self.db.query(CaseUserAssignment)
            .filter(CaseUserAssignment.case_id == case_id)
            .order_by(CaseUserAssignment.assigned_at.desc())
            .all()
        )

    def create_assignment(
        self,
        case_id: int,
        user_id: str,
        assigned_by: str,
    ):
        assignment = CaseUserAssignment(
            case_id=case_id,
            user_id=user_id,
            assigned_by=assigned_by,
        )

        self.db.add(assignment)
        self.db.flush()

        return assignment

    def delete_assignment(self, assignment):
        self.db.delete(assignment)
