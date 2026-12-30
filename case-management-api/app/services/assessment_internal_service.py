
import json
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import (
    Case,
    Document,
    CaseEvent,
    CaseUserAssignment,
    OutboxEvent,
    CaseAssessment,
    ApprovalRequest,
)
from app.models.case import utc_now

from app.schemas.assessment import (
    AssessmentResultRequest,
    AssessmentFailureRequest,
)


class AssessmentInternalService:

    def __init__(self, db: Session):
        self.db = db

    # -----------------------------------------------------
    # Validate event and retrieve case context
    # -----------------------------------------------------

    def get_event_context(self, event_id: UUID) -> dict:

        event = (
            self.db.query(OutboxEvent)
            .filter(OutboxEvent.id == event_id)
            .first()
        )

        if event is None:
            raise HTTPException(404, "Assessment event not found")

        if event.event_type != "CASE_ASSESSMENT_REQUESTED":
            raise HTTPException(409, "Unexpected event type")

        if event.status != "Published":
            raise HTTPException(
                409,
                "Assessment event has not been published",
            )

        try:
            payload = json.loads(event.payload)
            case_id = UUID(payload["case_id"])
            assignment_id = int(payload["assignment_id"])
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            raise HTTPException(
                409,
                "Invalid assessment event payload",
            )

        if case_id != event.case_id:
            raise HTTPException(409, "Event case ID mismatch")

        case = (
            self.db.query(Case)
            .filter(Case.id == case_id)
            .first()
        )

        if case is None:
            raise HTTPException(404, "Case not found")

        if payload.get("case_number") not in (None, case.case_number):
            raise HTTPException(409, "Event case number mismatch")

        assignment = (
            self.db.query(CaseUserAssignment)
            .filter(
                CaseUserAssignment.id == assignment_id,
                CaseUserAssignment.case_id == case_id,
            )
            .first()
        )

        if assignment is None:
            raise HTTPException(
                409,
                "Assignment no longer exists or does not belong to this case",
            )

        documents = (
            self.db.query(Document)
            .filter(Document.case_id == case_id)
            .order_by(Document.uploaded_at.asc())
            .all()
        )

        return {
            "event_id": str(event.id),
            "event_type": event.event_type,
            "case": {
                "case_id": str(case.id),
                "case_number": case.case_number,
                "applicant_name": case.applicant_name,
                "application_type": case.application_type,
                "status": case.status,
            },
            "assignment": {
                "assignment_id": assignment.id,
                "user_id": assignment.user_id,
                "assigned_at": assignment.assigned_at.isoformat(),
            },
            "documents": [
                {
                    "document_id": str(document.id),
                    "file_name": document.file_name,
                    "document_type": document.document_type,
                    "content_type": document.content_type,
                    "file_size": document.file_size,
                    "document_status": document.document_status,
                    "uploaded_at": document.uploaded_at.isoformat(),
                }
                for document in documents
            ],
        }

    # -----------------------------------------------------
    # Secure document retrieval
    # -----------------------------------------------------

    def get_document_content(
        self,
        event_id: UUID,
        case_id: UUID,
        document_id: UUID,
    ) -> tuple[bytes, Document]:

        context = self.get_event_context(event_id)

        if UUID(context["case"]["case_id"]) != case_id:
            raise HTTPException(
                409,
                "Document case does not match assessment event",
            )

        document = (
            self.db.query(Document)
            .filter(
                Document.id == document_id,
                Document.case_id == case_id,
            )
            .first()
        )

        if document is None:
            raise HTTPException(
                404,
                "Document not found for this case",
            )

        from app.services.blob_storage_service import (
            blob_storage_service,
        )

        try:
            content = blob_storage_service.download_document(
                document.blob_name
            )
        except Exception:
            raise HTTPException(
                502,
                "Unable to retrieve document from storage",
            )

        return content, document

    # -----------------------------------------------------
    # Lock assessment key for SQL Server
    # -----------------------------------------------------

    def _get_locked_assessment(
        self,
        event_id: UUID,
    ) -> CaseAssessment | None:

        statement = text("""
            SELECT *
            FROM case_assessments WITH (UPDLOCK, HOLDLOCK)
            WHERE event_id = :event_id
        """)

        result = self.db.execute(
            statement,
            {"event_id": str(event_id)},
        )

        row = result.mappings().first()

        if row is None:
            return None

        return self.db.get(CaseAssessment, row["id"])

    # -----------------------------------------------------
    # Create pending human approval request
    # -----------------------------------------------------

    def _create_assessment_approval(
        self,
        assessment: CaseAssessment,
        actor: str,
    ) -> ApprovalRequest:

        if not assessment.result:
            raise ValueError(
                "Cannot create approval without an assessment result"
            )

        assessment_result = json.loads(assessment.result)

        action_payload = {
            "assessment_id": str(assessment.id),
            "assessment_event_id": str(assessment.event_id),
            "case_id": str(assessment.case_id),
            "assignment_id": assessment.assignment_id,
            "agent_name": assessment.agent_name,
            "agent_version": assessment.agent_version,
            "assessment_result": assessment_result,
        }

        approval = ApprovalRequest(
            case_id=assessment.case_id,
            assessment_event_id=assessment.event_id,
            requested_action="ReviewCaseAssessment",
            action_payload=json.dumps(
                action_payload,
                ensure_ascii=False,
            ),
            justification=(
                "Human review is required for the completed "
                "AI case assessment. This request does not "
                "automatically approve or reject the immigration application."
            ),
            requested_by=actor,
            status="Pending",
        )

        self.db.add(approval)
        self.db.flush()

        self.db.add(
            CaseEvent(
                case_id=assessment.case_id,
                event_type="APPROVAL_REQUESTED",
                description=(
                    "Human review requested for AI assessment"
                ),
                actor=actor,
                event_data=json.dumps({
                    "approval_request_id": str(approval.id),
                    "assessment_id": str(assessment.id),
                    "assessment_event_id": str(
                        assessment.event_id
                    ),
                }),
            )
        )

        return approval

    # -----------------------------------------------------
    # Persist completed assessment and create approval
    # -----------------------------------------------------

    def save_result(
        self,
        request: AssessmentResultRequest,
        actor: str,
    ) -> dict:

        context = self.get_event_context(request.event_id)

        if UUID(context["case"]["case_id"]) != request.case_id:
            raise HTTPException(
                409,
                "Assessment case ID mismatch",
            )

        if (
            context["assignment"]["assignment_id"]
            != request.assignment_id
        ):
            raise HTTPException(
                409,
                "Assessment assignment ID mismatch",
            )

        try:
            assessment = self._get_locked_assessment(
                request.event_id
            )

            # An existing completed assessment must not produce
            # a second approval request on worker retries.
            if assessment and assessment.status == "Completed":

                assessment_id = str(assessment.id)

                approval = (
                    self.db.query(ApprovalRequest)
                    .filter(
                        ApprovalRequest.assessment_event_id
                        == request.event_id
                    )
                    .first()
                )

                if approval is not None:
                    approval_request_id = str(approval.id)
                    approval_status = approval.status

                    self.db.rollback()

                    return {
                        "assessment_id": assessment_id,
                        "status": "Completed",
                        "approval_request_id": approval_request_id,
                        "approval_status": approval_status,
                        "duplicate": True,
                    }

                # Recover an approval request if a completed
                # assessment exists without its approval.
                approval = self._create_assessment_approval(
                    assessment=assessment,
                    actor=actor,
                )

                approval_request_id = str(approval.id)
                approval_status = approval.status

                self.db.commit()

                return {
                    "assessment_id": assessment_id,
                    "status": "Completed",
                    "approval_request_id": approval_request_id,
                    "approval_status": approval_status,
                    "duplicate": True,
                }

            now = utc_now()

            if assessment is None:
                assessment = CaseAssessment(
                    event_id=request.event_id,
                    case_id=request.case_id,
                    assignment_id=request.assignment_id,
                    created_at=now,
                )

                self.db.add(assessment)

            assessment.status = "Completed"
            assessment.result = json.dumps(
                request.result,
                ensure_ascii=False,
            )
            assessment.agent_name = request.agent_name
            assessment.agent_version = request.agent_version
            assessment.error_message = None
            assessment.completed_at = now

            self.db.flush()

            self.db.add(
                CaseEvent(
                    case_id=request.case_id,
                    event_type="CASE_ASSESSMENT_COMPLETED",
                    description="AI case assessment completed",
                    actor=actor,
                    event_data=json.dumps({
                        "assessment_id": str(assessment.id),
                        "event_id": str(request.event_id),
                        "assignment_id": request.assignment_id,
                        "agent_name": request.agent_name,
                        "agent_version": request.agent_version,
                    }),
                )
            )

            approval = self._create_assessment_approval(
                assessment=assessment,
                actor=actor,
            )

            assessment_id = str(assessment.id)
            approval_request_id = str(approval.id)

            self.db.commit()

            return {
                "assessment_id": assessment_id,
                "status": "Completed",
                "approval_request_id": approval_request_id,
                "approval_status": "Pending",
                "duplicate": False,
            }

        except Exception:
            self.db.rollback()
            raise

    # -----------------------------------------------------
    # Record assessment failure
    # -----------------------------------------------------

    def record_failure(
        self,
        event_id: UUID,
        request: AssessmentFailureRequest,
        actor: str,
    ) -> dict:

        context = self.get_event_context(event_id)

        case_id = UUID(context["case"]["case_id"])
        assignment_id = context["assignment"]["assignment_id"]

        try:
            assessment = self._get_locked_assessment(event_id)

            if assessment and assessment.status == "Completed":
                assessment_id = str(assessment.id)

                self.db.rollback()

                return {
                    "assessment_id": assessment_id,
                    "status": "Completed",
                    "ignored": True,
                }

            now = utc_now()

            if assessment is None:
                assessment = CaseAssessment(
                    event_id=event_id,
                    case_id=case_id,
                    assignment_id=assignment_id,
                    created_at=now,
                )

                self.db.add(assessment)

            first_failure = assessment.status != "Failed"

            assessment.status = "Failed"
            assessment.error_message = request.error_message
            assessment.completed_at = now

            self.db.flush()

            if first_failure:
                self.db.add(
                    CaseEvent(
                        case_id=case_id,
                        event_type="CASE_ASSESSMENT_FAILED",
                        description="AI case assessment failed",
                        actor=actor,
                        event_data=json.dumps({
                            "assessment_id": str(assessment.id),
                            "event_id": str(event_id),
                            "assignment_id": assignment_id,
                            "error_message": request.error_message,
                        }),
                    )
                )

            assessment_id = str(assessment.id)

            self.db.commit()

            return {
                "assessment_id": assessment_id,
                "status": "Failed",
                "ignored": False,
            }

        except Exception:
            self.db.rollback()
            raise
