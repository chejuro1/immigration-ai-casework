
import json
import logging
import os
from typing import Any

from azure.ai.projects import AIProjectClient
from azure.identity import DefaultAzureCredential


DEFAULT_MAX_OUTPUT_TOKENS = 6000


class FoundryAssessmentClient:
    """
    Invoke a dedicated Azure AI Foundry assessment agent.

    Uses managed identity through DefaultAzureCredential.
    Temporary uploaded files are deleted after the assessment.

    Supports PDF documents only in this initial implementation.

    The configured agent version is retained for traceability.
    The current OpenAI agent endpoint is name-based, so the configured
    version does not guarantee version-pinned execution.

    File operations use the project-scoped OpenAI client.
    Agent Responses API operations use the agent-scoped OpenAI client.
    """

    def __init__(
        self,
        project_client=None,
        openai_client=None,
        files_client=None,
        credential=None,
        max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS,
    ):
        self.endpoint = os.getenv("FOUNDRY_PROJECT_ENDPOINT")
        self.agent_name = os.getenv("FOUNDRY_ASSESSMENT_AGENT_NAME")
        self.agent_version = os.getenv(
            "FOUNDRY_ASSESSMENT_AGENT_VERSION"
        )

        if not self.endpoint:
            raise ValueError(
                "Missing configuration: FOUNDRY_PROJECT_ENDPOINT"
            )

        if not self.agent_name:
            raise ValueError(
                "Missing configuration: FOUNDRY_ASSESSMENT_AGENT_NAME"
            )

        if not self.agent_version:
            raise ValueError(
                "Missing configuration: FOUNDRY_ASSESSMENT_AGENT_VERSION"
            )

        if (
            isinstance(max_output_tokens, bool)
            or not isinstance(max_output_tokens, int)
            or max_output_tokens <= 0
        ):
            raise ValueError("max_output_tokens must be positive")

        self.max_output_tokens = max_output_tokens

        self._owns_credential = (
            credential is None and project_client is None
        )
        self.credential = credential

        if self.credential is None and project_client is None:
            self.credential = DefaultAzureCredential()

        self._owns_project_client = project_client is None
        self.project_client = project_client

        self.openai_client = openai_client
        self.files_client = files_client

        try:
            if self.project_client is None:
                self.project_client = AIProjectClient(
                    endpoint=self.endpoint,
                    credential=self.credential,
                    allow_preview=True,
                )

            # Project-scoped client:
            # Used for Files API operations (upload/delete).
            if self.files_client is None:
                self.files_client = (
                    self.project_client.get_openai_client()
                )

            # Agent-scoped client:
            # Used for Responses API operations.
            if self.openai_client is None:
                self.openai_client = (
                    self.project_client.get_openai_client(
                        agent_name=self.agent_name
                    )
                )

        except Exception:
            self.close()
            raise

    def assess(
        self,
        assessment_input: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Upload PDF documents, invoke the configured Foundry agent,
        and return its JSON assessment.
        """

        if not isinstance(assessment_input, dict):
            raise ValueError("Assessment input must be an object")

        documents = assessment_input.get("documents")

        if not isinstance(documents, list) or not documents:
            raise ValueError(
                "Assessment requires at least one document"
            )

        uploaded_file_ids = []

        try:
            input_items = self._build_input_items(
                assessment_input,
                documents,
                uploaded_file_ids,
            )

            # Instructions are configured on the Foundry prompt agent.
            # Do not override them here with a second prompt copy.
            response = self.openai_client.responses.create(
                input=input_items,
                max_output_tokens=self.max_output_tokens,
            )

            output_text = getattr(response, "output_text", None)

            if not isinstance(output_text, str) or not output_text.strip():
                raise ValueError(
                    "Foundry agent returned an empty assessment"
                )

            return self._parse_result(output_text)

        finally:
            for file_id in uploaded_file_ids:
                try:
                    self.files_client.files.delete(file_id)
                except Exception:
                    logging.error(
                        "Failed to delete temporary Foundry file"
                    )

    def _build_input_items(
        self,
        assessment_input: dict[str, Any],
        documents: list[dict[str, Any]],
        uploaded_file_ids: list[str],
    ) -> list[dict[str, Any]]:
        """Create Responses API input items from case data and PDFs."""

        case = assessment_input.get("case")
        assignment = assessment_input.get("assignment")

        if not isinstance(case, dict):
            raise ValueError("Invalid case information")

        if not isinstance(assignment, dict):
            raise ValueError("Invalid assignment information")

        metadata_items = []

        for document in documents:
            if not isinstance(document, dict):
                raise ValueError("Invalid document input")

            metadata = document.get("metadata")
            content = document.get("content")

            if not isinstance(metadata, dict):
                raise ValueError("Invalid document metadata")

            if not isinstance(content, bytes) or not content:
                raise ValueError("Invalid document content")

            file_name = metadata.get("file_name")
            content_type = metadata.get("content_type")

            if (
                not isinstance(file_name, str)
                or not file_name.lower().endswith(".pdf")
            ):
                raise ValueError(
                    "Only PDF documents are supported"
                )

            if content_type not in (
                "application/pdf",
                "application/x-pdf",
            ):
                raise ValueError(
                    "Unsupported document content type"
                )

            # Upload through the project-scoped Files API.
            upload = self.files_client.files.create(
                file=(file_name, content, "application/pdf"),
                purpose="assistants",
            )

            file_id = getattr(upload, "id", None)

            if not isinstance(file_id, str) or not file_id:
                raise ValueError(
                    "Foundry file upload returned no file ID"
                )

            uploaded_file_ids.append(file_id)

            metadata_items.append(
                {
                    "document_id": metadata.get("document_id"),
                    "file_name": file_name,
                    "document_type": metadata.get("document_type"),
                    "file_size": len(content),
                    "file_id": file_id,
                }
            )

        case_context = {
            "schema_version": assessment_input.get("schema_version"),
            "event": assessment_input.get("event"),
            "case": case,
            "assignment": assignment,
            "documents": metadata_items,
        }

        input_items = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_text",
                        "text": (
                            "Analyze the following case context and "
                            "the attached PDF documents. Return only "
                            "the requested JSON assessment.\n\n"
                            + json.dumps(
                                case_context,
                                ensure_ascii=False,
                                default=str,
                            )
                        ),
                    }
                ],
            }
        ]

        for document in metadata_items:
            input_items[0]["content"].append(
                {
                    "type": "input_file",
                    "file_id": document["file_id"],
                }
            )

        return input_items

    @staticmethod
    def _parse_result(output_text: str) -> dict[str, Any]:
        """Parse and minimally validate the agent JSON response."""

        try:
            result = json.loads(output_text)
        except json.JSONDecodeError as exc:
            raise ValueError(
                "Foundry agent returned invalid JSON"
            ) from exc

        if not isinstance(result, dict):
            raise ValueError(
                "Foundry assessment must be a JSON object"
            )

        required_fields = {
            "overall_assessment",
            "findings",
            "evidence",
            "missing_information",
            "contradictions",
            "recommendations",
            "confidence",
            "limitations",
        }

        missing_fields = required_fields - result.keys()

        if missing_fields:
            raise ValueError(
                "Foundry assessment is missing required fields"
            )

        if not isinstance(result["overall_assessment"], str):
            raise ValueError("Invalid overall assessment")

        for field in (
            "findings",
            "evidence",
            "missing_information",
            "contradictions",
            "recommendations",
            "limitations",
        ):
            if not isinstance(result[field], list):
                raise ValueError(
                    f"Invalid assessment field: {field}"
                )

        if not isinstance(result["confidence"], dict):
            raise ValueError("Invalid confidence information")

        return result

    def close(self) -> None:
        """Close owned SDK clients and credentials."""

        if self._owns_project_client and self.project_client is not None:
            try:
                self.project_client.close()
            except Exception:
                logging.warning(
                    "Could not close Foundry project client"
                )

        if self._owns_credential and self.credential is not None:
            try:
                self.credential.close()
            except Exception:
                logging.warning(
                    "Could not close Foundry credential"
                )
