
import logging
import os
from typing import Any

from consumer.assessment_consumer import (
    AssessmentConsumer,
    validate_assessment_event,
)
from consumer.foundry_assessment_client import (
    FoundryAssessmentClient,
)


DEFAULT_MAX_DOCUMENT_SIZE_BYTES = 10 * 1024 * 1024
DEFAULT_MAX_TOTAL_DOCUMENT_SIZE_BYTES = 25 * 1024 * 1024


def _read_positive_limit(
    environment_variable: str,
    default: int,
) -> int:
    """Read a positive integer limit from an environment variable."""

    raw_value = os.getenv(environment_variable)

    if raw_value is None:
        return default

    try:
        value = int(raw_value)
    except ValueError as exc:
        raise ValueError(
            f"Invalid configuration: {environment_variable}"
        ) from exc

    if value <= 0:
        raise ValueError(
            f"Configuration must be positive: {environment_variable}"
        )

    return value


class AssessmentOrchestrator:
    """
    Orchestrate case assessment using authorized internal APIs
    and a dedicated Azure AI Foundry assessment agent.

    This class does not access SQL or Blob Storage directly.
    """

    def __init__(
        self,
        consumer: AssessmentConsumer | None = None,
        foundry_client: FoundryAssessmentClient | None = None,
    ):
        self._owns_consumer = consumer is None
        self.consumer = consumer or AssessmentConsumer()

        self._owns_foundry_client = foundry_client is None
        self.foundry_client = foundry_client

        self.max_document_size_bytes = _read_positive_limit(
            "ASSESSMENT_MAX_DOCUMENT_SIZE_BYTES",
            DEFAULT_MAX_DOCUMENT_SIZE_BYTES,
        )

        self.max_total_document_size_bytes = _read_positive_limit(
            "ASSESSMENT_MAX_TOTAL_DOCUMENT_SIZE_BYTES",
            DEFAULT_MAX_TOTAL_DOCUMENT_SIZE_BYTES,
        )

    def _get_foundry_client(self) -> FoundryAssessmentClient:
        """Create the Foundry client lazily when first required."""

        if self.foundry_client is None:
            self.foundry_client = FoundryAssessmentClient()

        return self.foundry_client

    def prepare_assessment(
        self,
        message_body: bytes,
    ) -> dict[str, Any]:
        """
        Validate an event and retrieve its case context and documents.

        Document content remains in memory as bytes. It is never logged.
        """

        event = validate_assessment_event(message_body)

        event_id = event["event_id"]
        case_id = event["case_id"]
        expected_assignment_id = event["payload"]["assignment_id"]

        logging.info(
            "Preparing assessment input for event %s",
            event_id,
        )

        api = self.consumer.get_api_client()

        try:
            with api:
                context = self.consumer.get_event_context(
                    api=api,
                    event_id=event_id,
                )

                self._validate_context(
                    context=context,
                    event_id=event_id,
                    case_id=case_id,
                    assignment_id=expected_assignment_id,
                )

                documents = self._load_documents(
                    api=api,
                    event_id=event_id,
                    case_id=case_id,
                    document_metadata=context["documents"],
                )

        except Exception:
            logging.exception(
                "Failed to prepare assessment input for event %s",
                event_id,
            )
            raise

        logging.info(
            "Prepared assessment input for event %s: %s document(s)",
            event_id,
            len(documents),
        )

        return {
            "schema_version": "1.0",
            "event": {
                "event_id": event_id,
                "event_type": event["event_type"],
            },
            "case": context["case"],
            "assignment": context["assignment"],
            "documents": documents,
        }

    def process_assessment(
        self,
        message_body: bytes,
    ) -> dict[str, Any]:
        """
        Retrieve documents, invoke Foundry, and persist the result.

        Foundry execution failures are reported through the internal API.
        Result-submission failures propagate without being reported as
        Foundry assessment failures, allowing Service Bus retries.
        """

        assessment_input = self.prepare_assessment(message_body)

        event_id = assessment_input["event"]["event_id"]
        case_id = assessment_input["case"]["case_id"]
        assignment_id = assessment_input["assignment"]["assignment_id"]

        try:
            foundry = self._get_foundry_client()

            assessment_result = foundry.assess(
                assessment_input
            )

        except Exception as exc:
            # Do not include document contents, prompts, or personal
            # information in persisted failure messages.
            safe_error_message = (
                "Foundry assessment failed: "
                f"{type(exc).__name__}"
            )

            logging.exception(
                "Foundry assessment failed for event %s",
                event_id,
            )

            try:
                api = self.consumer.get_api_client()

                with api:
                    self.consumer.record_assessment_failure(
                        api=api,
                        event_id=event_id,
                        error_message=safe_error_message,
                    )

            except Exception:
                logging.exception(
                    "Could not record assessment failure for event %s",
                    event_id,
                )

            # Preserve the original exception so Service Bus can retry.
            raise

        if not isinstance(assessment_result, dict) or not assessment_result:
            raise ValueError(
                "Foundry returned an invalid assessment result"
            )

        result_payload = {
            "event_id": event_id,
            "case_id": case_id,
            "assignment_id": assignment_id,
            "result": assessment_result,
            "agent_name": foundry.agent_name,
            "agent_version": foundry.agent_version,
        }

        logging.info(
            "Submitting assessment result for event %s",
            event_id,
        )

        # Deliberately outside the Foundry exception handler.
        # A persistence failure must not be recorded as an AI failure.
        api = self.consumer.get_api_client()

        with api:
            submission = self.consumer.submit_assessment_result(
                api=api,
                result=result_payload,
            )

        logging.info(
            "Assessment result submitted for event %s with status %s",
            event_id,
            submission.get("status", "unknown"),
        )

        return submission

    @staticmethod
    def _validate_context(
        context: dict,
        event_id: str,
        case_id: str,
        assignment_id: int,
    ) -> None:
        """Ensure the API returned context for the requested event."""

        if context.get("event_id") != event_id:
            raise ValueError("Assessment context event ID mismatch")

        if context["case"].get("case_id") != case_id:
            raise ValueError("Assessment context case ID mismatch")

        actual_assignment_id = context["assignment"].get(
            "assignment_id"
        )

        if actual_assignment_id != assignment_id:
            raise ValueError(
                "Assessment context assignment ID mismatch"
            )

    def _load_documents(
        self,
        api,
        event_id: str,
        case_id: str,
        document_metadata: list,
    ) -> list[dict[str, Any]]:
        """Download documents through the internal API with size limits."""

        if not isinstance(document_metadata, list):
            raise ValueError("Invalid assessment document list")

        documents = []
        total_size = 0

        for metadata in document_metadata:
            if not isinstance(metadata, dict):
                raise ValueError("Invalid document metadata")

            declared_size = metadata.get("file_size")

            if declared_size is not None:
                if (
                    isinstance(declared_size, bool)
                    or not isinstance(declared_size, int)
                    or declared_size < 0
                ):
                    raise ValueError("Invalid document file size")

                if declared_size > self.max_document_size_bytes:
                    raise ValueError(
                        "Document exceeds the configured size limit"
                    )

                if (
                    total_size + declared_size
                    > self.max_total_document_size_bytes
                ):
                    raise ValueError(
                        "Documents exceed the configured total size limit"
                    )

            content = self.consumer.get_document_content(
                api=api,
                event_id=event_id,
                case_id=case_id,
                document=metadata,
            )

            actual_size = len(content)

            if actual_size > self.max_document_size_bytes:
                raise ValueError(
                    "Downloaded document exceeds the configured size limit"
                )

            total_size += actual_size

            if total_size > self.max_total_document_size_bytes:
                raise ValueError(
                    "Downloaded documents exceed the configured total size limit"
                )

            documents.append(
                {
                    "metadata": {
                        "document_id": metadata["document_id"],
                        "file_name": metadata["file_name"],
                        "document_type": metadata.get("document_type"),
                        "content_type": metadata.get("content_type"),
                        "file_size": actual_size,
                        "document_status": metadata.get(
                            "document_status"
                        ),
                        "uploaded_at": metadata.get("uploaded_at"),
                    },
                    "content": content,
                }
            )

        return documents

    def close(self) -> None:
        """Close owned clients independently without masking processing errors."""

        if self._owns_foundry_client and self.foundry_client is not None:
            try:
                self.foundry_client.close()
            except Exception:
                logging.exception(
                    "Failed to close the owned Foundry assessment client."
                )

        if self._owns_consumer:
            try:
                self.consumer.close()
            except Exception:
                logging.exception(
                    "Failed to close the owned assessment consumer."
                )
