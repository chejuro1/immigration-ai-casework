
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import Case, Document, CaseUserAssignment
from app.core.security import CurrentUser


class CaseRepository:

    def __init__(self, db: Session):
        self.db = db

    def get_all(self, current_user: CurrentUser) -> list[dict]:
        query = (
            self.db.query(
                Case,
                func.count(Document.id).label("documents_count"),
            )
            .outerjoin(Document, Document.case_id == Case.id)
        )

        # Administrators can see all cases.
        # Other users can only see cases assigned to them.
        if "Administrator" not in current_user.roles:
            assigned_case = (
                self.db.query(CaseUserAssignment.id)
                .filter(
                    CaseUserAssignment.case_id == Case.id,
                    CaseUserAssignment.user_id == current_user.user_id,
                )
                .exists()
            )

            query = query.filter(assigned_case)

        rows = (
            query
            .group_by(
                Case.id,
                Case.case_number,
                Case.applicant_name,
                Case.application_type,
                Case.status,
                Case.created_at,
                Case.updated_at,
            )
            .order_by(Case.created_at.desc())
            .all()
        )

        return [
            {
                "case_id": case.case_number,
                "applicant_name": case.applicant_name,
                "application_type": case.application_type,
                "status": case.status,
                "documents_count": documents_count,
            }
            for case, documents_count in rows
        ]

    def get_by_id(self, case_id: str) -> Case | None:
        return (
            self.db.query(Case)
            .filter(Case.case_number == case_id)
            .first()
        )

    def get_summary_by_id(self, case_id: str) -> dict | None:
        row = (
            self.db.query(
                Case,
                func.count(Document.id).label("documents_count"),
            )
            .outerjoin(Document, Document.case_id == Case.id)
            .filter(Case.case_number == case_id)
            .group_by(
                Case.id,
                Case.case_number,
                Case.applicant_name,
                Case.application_type,
                Case.status,
                Case.created_at,
                Case.updated_at,
            )
            .first()
        )

        if row is None:
            return None

        case, documents_count = row

        return {
            "case_id": case.case_number,
            "applicant_name": case.applicant_name,
            "application_type": case.application_type,
            "status": case.status,
            "documents_count": documents_count,
        }
