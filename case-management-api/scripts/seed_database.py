
import json

from app.core.database import SessionLocal
from app.models import Case, CaseEvent


def seed_database():
    db = SessionLocal()

    sample_cases = [
        {
            "case_number": "IMM-1001",
            "applicant_name": "John Doe",
            "application_type": "Permanent Residence",
            "status": "Submitted",
        },
        {
            "case_number": "IMM-1002",
            "applicant_name": "Jane Smith",
            "application_type": "Work Permit",
            "status": "Under Review",
        },
    ]

    try:
        for case_data in sample_cases:
            existing_case = (
                db.query(Case)
                .filter_by(case_number=case_data["case_number"])
                .first()
            )

            if existing_case:
                print(f"Case already exists: {case_data['case_number']}")
                continue

            case = Case(**case_data)
            db.add(case)
            db.flush()

            event = CaseEvent(
                case_id=case.id,
                event_type="CaseCreated",
                description=f"Case {case.case_number} created",
                actor="system",
                event_data=json.dumps({
                    "source": "database_seed",
                    "status": case.status,
                }),
            )

            db.add(event)
            print(f"Created case: {case.case_number}")

        db.commit()
        print("Database seeding completed successfully.")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    seed_database()
