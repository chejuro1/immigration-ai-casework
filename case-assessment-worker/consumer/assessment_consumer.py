
import json
import os
from urllib.parse import quote
from uuid import UUID

import httpx
from azure.identity import DefaultAzureCredential


API_SCOPE = (
    "api://26de6405-2d07-4010-835e-6b2f81d97301/.default"
)


def validate_assessment_event(message_body: bytes) -> dict:
    """Validate the published transactional outbox event."""

    try:
        event = json.loads(message_body)

        event_id = UUID(str(event["event_id"]))
        case_id = UUID(str(event["case_id"]))

        event_type = event["event_type"]
        payload = event["payload"]

        payload_case_id = UUID(str(payload["case_id"]))
        assignment_id = int(payload["assignment_id"])
        case_number = str(payload["case_number"])

    except (
        json.JSONDecodeError,
        UnicodeDecodeError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        raise ValueError(
            "Invalid assessment event structure"
        ) from exc

    if event_type != "CASE_ASSESSMENT_REQUESTED":
        raise ValueError("Unsupported event type")

    if case_id != payload_case_id:
        raise ValueError("Event case ID mismatch")

    if assignment_id <= 0:
        raise ValueError("Invalid assignment ID")

    if not case_number.strip():
        raise ValueError("Invalid case number")

    return {
        **event,
        "event_id": str(event_id),
        "case_id": str(case_id),
        "payload": {
            **payload,
            "case_id": str(payload_case_id),
            "assignment_id": assignment_id,
            "case_number": case_number,
        },
    }


class AssessmentConsumer:
    """Authenticated client for the internal case assessment API."""

    def __init__(self):
        self.api_base_url = os.environ[
            "CASE_API_BASE_URL"
        ].rstrip("/")

        self.credential = DefaultAzureCredential()

    def get_api_client(self) -> httpx.Client:
        token = self.credential.get_token(
            API_SCOPE
        ).token

        return httpx.Client(
            base_url=self.api_base_url,
            headers={
                "Authorization": f"Bearer {token}"
            },
            timeout=60.0,
        )

    def get_event_context(
        self,
        api: httpx.Client,
        event_id: str,
    ) -> dict:
        response = api.get(
            f"/internal/assessment/events/{event_id}"
        )

        response.raise_for_status()

        context = response.json()

        if context.get("event_id") != event_id:
            raise ValueError("API event ID mismatch")

        if context.get("event_type") != (
            "CASE_ASSESSMENT_REQUESTED"
        ):
            raise ValueError("Unexpected API event type")

        if not isinstance(context.get("case"), dict):
            raise ValueError("Invalid case context")

        if not isinstance(context.get("assignment"), dict):
            raise ValueError("Invalid assignment context")

        if not isinstance(context.get("documents"), list):
            raise ValueError("Invalid document list")

        return context

    def get_document_content(
        self,
        api: httpx.Client,
        event_id: str,
        case_id: str,
        document: dict,
    ) -> bytes:
        """Download and validate a document through the internal API."""

        if not isinstance(document, dict):
            raise ValueError("Invalid document metadata")

        try:
            event_uuid = UUID(event_id)
            case_uuid = UUID(case_id)
            document_uuid = UUID(
                str(document["document_id"])
            )

            file_name = str(document["file_name"])
            expected_file_size = document.get("file_size")
            expected_content_type = (
                document.get("content_type")
                or "application/octet-stream"
            )

        except (TypeError, ValueError, KeyError) as exc:
            raise ValueError(
                "Invalid document metadata or identifiers"
            ) from exc

        if not file_name.strip():
            raise ValueError("Invalid document filename")

        if not isinstance(expected_content_type, str):
            raise ValueError("Invalid document content type")

        if expected_file_size is not None:
            if (
                isinstance(expected_file_size, bool)
                or not isinstance(expected_file_size, int)
                or expected_file_size < 0
            ):
                raise ValueError("Invalid document file size")

        response = api.get(
            "/internal/assessment/events/"
            f"{event_uuid}/cases/{case_uuid}/documents/"
            f"{document_uuid}"
        )

        response.raise_for_status()

        content = response.content

        if not content:
            raise ValueError(
                "The requested document is empty"
            )

        actual_content_type = response.headers.get(
            "content-type",
            "",
        ).split(";", 1)[0].strip().lower()

        if actual_content_type != (
            expected_content_type.split(";", 1)[0]
            .strip()
            .lower()
        ):
            raise ValueError(
                "Downloaded document content type mismatch"
            )

        expected_disposition = (
            "attachment; filename*=UTF-8''"
            f"{quote(file_name, safe='')}"
        )

        actual_disposition = response.headers.get(
            "content-disposition",
            "",
        )

        if actual_disposition != expected_disposition:
            raise ValueError(
                "Downloaded document filename mismatch"
            )

        if expected_file_size is not None:
            if len(content) != expected_file_size:
                raise ValueError(
                    "Downloaded document file size mismatch"
                )

        content_length = response.headers.get(
            "content-length"
        )

        if content_length is not None:
            try:
                declared_content_length = int(content_length)
            except ValueError as exc:
                raise ValueError(
                    "Invalid HTTP content length"
                ) from exc

            if declared_content_length != len(content):
                raise ValueError(
                    "HTTP content length mismatch"
                )

        return content

    def submit_assessment_result(
        self,
        api: httpx.Client,
        result: dict,
    ) -> dict:
        """Persist a completed assessment through the internal API."""

        if not isinstance(result, dict) or not result:
            raise ValueError(
                "Assessment result must be a non-empty object"
            )

        response = api.post(
            "/internal/assessment/results",
            json=result,
        )

        response.raise_for_status()

        data = response.json()

        if not isinstance(data, dict):
            raise ValueError(
                "Invalid assessment result response"
            )

        return data

    def record_assessment_failure(
        self,
        api: httpx.Client,
        event_id: str,
        error_message: str,
    ) -> dict:
        """Record an assessment failure through the internal API."""

        try:
            event_uuid = UUID(event_id)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "Invalid assessment event ID"
            ) from exc

        if (
            not isinstance(error_message, str)
            or not error_message.strip()
        ):
            raise ValueError(
                "Assessment failure message cannot be empty"
            )

        response = api.post(
            f"/internal/assessment/events/{event_uuid}/failed",
            json={
                "error_message": error_message[:4000]
            },
        )

        response.raise_for_status()

        data = response.json()

        if not isinstance(data, dict):
            raise ValueError(
                "Invalid assessment failure response"
            )

        return data

    def close(self):
        self.credential.close()
