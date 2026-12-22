
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from consumer.foundry_assessment_client import (
    FoundryAssessmentClient,
)


@pytest.fixture
def foundry_environment(monkeypatch):
    monkeypatch.setenv(
        "FOUNDRY_PROJECT_ENDPOINT",
        "https://example.services.ai.azure.com/api/projects/test",
    )
    monkeypatch.setenv(
        "FOUNDRY_ASSESSMENT_AGENT_NAME",
        "test-assessment-agent",
    )
    monkeypatch.setenv(
        "FOUNDRY_ASSESSMENT_AGENT_VERSION",
        "1",
    )


@pytest.fixture
def assessment_input():
    return {
        "schema_version": "1.0",
        "event": {
            "event_id": "event-123",
            "event_type": "CASE_ASSESSMENT_REQUESTED",
        },
        "case": {
            "case_id": "case-123",
            "case_number": "IMM-1001",
        },
        "assignment": {
            "assignment_id": 1,
        },
        "documents": [
            {
                "metadata": {
                    "document_id": "doc-123",
                    "file_name": "passport.pdf",
                    "document_type": "Passport",
                    "content_type": "application/pdf",
                },
                "content": b"%PDF-1.4 test document",
            }
        ],
    }


@pytest.fixture
def valid_result():
    return {
        "overall_assessment": "Documents reviewed.",
        "findings": [
            {
                "finding": "Passport provided",
                "severity": "low",
                "explanation": "A passport document was supplied.",
            }
        ],
        "evidence": [
            {
                "document_id": "doc-123",
                "file_name": "passport.pdf",
                "page_reference": "unknown",
                "observation": "Passport document supplied.",
            }
        ],
        "missing_information": [],
        "contradictions": [],
        "recommendations": [
            "Officer should verify document details."
        ],
        "confidence": {
            "level": "medium",
            "explanation": "Limited document review.",
        },
        "limitations": [
            "This is an advisory assessment."
        ],
    }


@pytest.fixture
def mocked_clients():
    project_client = MagicMock()
    openai_client = MagicMock()

    project_client.get_openai_client.return_value = openai_client

    return project_client, openai_client


def make_client(project_client, openai_client):
    return FoundryAssessmentClient(
        project_client=project_client,
        openai_client=openai_client,
        credential=MagicMock(),
    )


def test_successful_assessment_and_file_cleanup(
    foundry_environment,
    assessment_input,
    valid_result,
    mocked_clients,
):
    project_client, openai_client = mocked_clients

    openai_client.files.create.return_value = SimpleNamespace(
        id="file-123"
    )

    openai_client.responses.create.return_value = SimpleNamespace(
        output_text=json.dumps(valid_result)
    )

    client = make_client(project_client, openai_client)

    result = client.assess(assessment_input)

    assert result == valid_result

    # No runtime agent metadata lookup is required.
    project_client.agents.get_version.assert_not_called()

    openai_client.files.create.assert_called_once()
    openai_client.responses.create.assert_called_once()

    # The Foundry agent owns its configured instructions.
    response_call = openai_client.responses.create.call_args

    assert "instructions" not in response_call.kwargs
    assert response_call.kwargs["max_output_tokens"] == 6000

    openai_client.files.delete.assert_called_once_with("file-123")


def test_agent_name_is_used_when_creating_openai_client(
    foundry_environment,
    mocked_clients,
):
    project_client, openai_client = mocked_clients

    FoundryAssessmentClient(
        project_client=project_client,
        credential=MagicMock(),
    )

    calls = project_client.get_openai_client.call_args_list

    assert len(calls) == 2
    assert calls[0].kwargs == {}
    assert calls[1].kwargs == {
        "agent_name": "test-assessment-agent"
    }
def test_configured_agent_version_is_retained_for_traceability(
    foundry_environment,
    mocked_clients,
):
    project_client, openai_client = mocked_clients

    client = make_client(project_client, openai_client)

    assert client.agent_name == "test-assessment-agent"
    assert client.agent_version == "1"

    project_client.agents.get_version.assert_not_called()


def test_file_deleted_when_agent_call_fails(
    foundry_environment,
    assessment_input,
    mocked_clients,
):
    project_client, openai_client = mocked_clients

    openai_client.files.create.return_value = SimpleNamespace(
        id="file-456"
    )

    openai_client.responses.create.side_effect = RuntimeError(
        "Simulated Foundry failure"
    )

    client = make_client(project_client, openai_client)

    with pytest.raises(RuntimeError):
        client.assess(assessment_input)

    openai_client.files.delete.assert_called_once_with("file-456")


def test_unsupported_document_format_is_rejected(
    foundry_environment,
    assessment_input,
    mocked_clients,
):
    project_client, openai_client = mocked_clients

    assessment_input["documents"][0]["metadata"]["file_name"] = (
        "passport.docx"
    )

    client = make_client(project_client, openai_client)

    with pytest.raises(ValueError, match="Only PDF"):
        client.assess(assessment_input)

    openai_client.files.create.assert_not_called()
    openai_client.responses.create.assert_not_called()


def test_empty_document_content_is_rejected(
    foundry_environment,
    assessment_input,
    mocked_clients,
):
    project_client, openai_client = mocked_clients

    assessment_input["documents"][0]["content"] = b""

    client = make_client(project_client, openai_client)

    with pytest.raises(ValueError, match="Invalid document content"):
        client.assess(assessment_input)

    openai_client.files.create.assert_not_called()


def test_invalid_json_response_is_rejected(
    foundry_environment,
    assessment_input,
    mocked_clients,
):
    project_client, openai_client = mocked_clients

    openai_client.files.create.return_value = SimpleNamespace(
        id="file-789"
    )

    openai_client.responses.create.return_value = SimpleNamespace(
        output_text="not valid json"
    )

    client = make_client(project_client, openai_client)

    with pytest.raises(ValueError, match="invalid JSON"):
        client.assess(assessment_input)

    openai_client.files.delete.assert_called_once_with("file-789")


def test_missing_required_result_field_is_rejected(
    foundry_environment,
    assessment_input,
    mocked_clients,
):
    project_client, openai_client = mocked_clients

    incomplete_result = {
        "overall_assessment": "Review completed."
    }

    openai_client.files.create.return_value = SimpleNamespace(
        id="file-999"
    )

    openai_client.responses.create.return_value = SimpleNamespace(
        output_text=json.dumps(incomplete_result)
    )

    client = make_client(project_client, openai_client)

    with pytest.raises(ValueError, match="missing required fields"):
        client.assess(assessment_input)

    openai_client.files.delete.assert_called_once_with("file-999")


def test_missing_agent_configuration_is_rejected(monkeypatch):
    monkeypatch.delenv(
        "FOUNDRY_ASSESSMENT_AGENT_NAME",
        raising=False,
    )

    monkeypatch.setenv(
        "FOUNDRY_PROJECT_ENDPOINT",
        "https://example.services.ai.azure.com/api/projects/test",
    )

    monkeypatch.setenv(
        "FOUNDRY_ASSESSMENT_AGENT_VERSION",
        "1",
    )

    with pytest.raises(
        ValueError,
        match="FOUNDRY_ASSESSMENT_AGENT_NAME",
    ):
        FoundryAssessmentClient(
            project_client=MagicMock(),
            openai_client=MagicMock(),
            credential=MagicMock(),
        )


def test_empty_document_list_is_rejected(
    foundry_environment,
    assessment_input,
    mocked_clients,
):
    project_client, openai_client = mocked_clients

    assessment_input["documents"] = []

    client = make_client(project_client, openai_client)

    with pytest.raises(ValueError, match="at least one document"):
        client.assess(assessment_input)

    openai_client.files.create.assert_not_called()
    openai_client.responses.create.assert_not_called()


def test_non_object_response_is_rejected(
    foundry_environment,
    assessment_input,
    mocked_clients,
):
    project_client, openai_client = mocked_clients

    openai_client.files.create.return_value = SimpleNamespace(
        id="file-100"
    )

    openai_client.responses.create.return_value = SimpleNamespace(
        output_text=json.dumps(["unexpected", "list"])
    )

    client = make_client(project_client, openai_client)

    with pytest.raises(ValueError, match="must be a JSON object"):
        client.assess(assessment_input)

    openai_client.files.delete.assert_called_once_with("file-100")


def test_missing_agent_version_configuration_is_rejected(monkeypatch):
    monkeypatch.setenv(
        "FOUNDRY_PROJECT_ENDPOINT",
        "https://example.services.ai.azure.com/api/projects/test",
    )
    monkeypatch.setenv(
        "FOUNDRY_ASSESSMENT_AGENT_NAME",
        "test-assessment-agent",
    )
    monkeypatch.delenv(
        "FOUNDRY_ASSESSMENT_AGENT_VERSION",
        raising=False,
    )

    with pytest.raises(
        ValueError,
        match="FOUNDRY_ASSESSMENT_AGENT_VERSION",
    ):
        FoundryAssessmentClient(
            project_client=MagicMock(),
            openai_client=MagicMock(),
            credential=MagicMock(),
        )
