
import json
import unittest
from unittest.mock import MagicMock
from uuid import uuid4

from consumer.assessment_orchestrator import AssessmentOrchestrator


EVENT_ID = str(uuid4())
CASE_ID = str(uuid4())
ASSIGNMENT_ID = 12


def valid_event():
    return {
        "event_id": EVENT_ID,
        "case_id": CASE_ID,
        "event_type": "CASE_ASSESSMENT_REQUESTED",
        "payload": {
            "case_id": CASE_ID,
            "case_number": "IMM-1001",
            "assignment_id": ASSIGNMENT_ID,
        },
    }


def valid_context():
    return {
        "event_id": EVENT_ID,
        "event_type": "CASE_ASSESSMENT_REQUESTED",
        "case": {
            "case_id": CASE_ID,
            "case_number": "IMM-1001",
        },
        "assignment": {
            "assignment_id": ASSIGNMENT_ID,
        },
        "documents": [
            {
                "document_id": str(uuid4()),
                "file_name": "test-document.pdf",
                "document_type": "Supporting document",
                "content_type": "application/pdf",
                "file_size": 12,
                "document_status": "Available",
                "uploaded_at": None,
            }
        ],
    }


def valid_assessment_result():
    return {
        "overall_assessment": "Further review required",
        "findings": [],
        "evidence": [],
        "missing_information": [],
        "contradictions": [],
        "recommendations": [],
        "confidence": {
            "level": "medium",
            "explanation": "Synthetic test result",
        },
        "limitations": [],
    }


class FakeApi:

    def __init__(self):
        self.entered = False
        self.exited = False

    def __enter__(self):
        self.entered = True
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.exited = True
        return False


class FakeConsumer:

    def __init__(self):
        self.api = FakeApi()
        self.context = valid_context()
        self.document_content = b"synthetic pdf"
        self.submitted_result = None
        self.failure_event_id = None
        self.failure_message = None
        self.submission_error = None
        self.failure_error = None
        self.closed = False

    def get_api_client(self):
        return self.api

    def get_event_context(self, api, event_id):
        return self.context

    def get_document_content(
        self,
        api,
        event_id,
        case_id,
        document,
    ):
        return self.document_content

    def submit_assessment_result(self, api, result):
        if self.submission_error:
            raise self.submission_error

        self.submitted_result = result

        return {
            "assessment_id": str(uuid4()),
            "status": "Completed",
            "duplicate": False,
        }

    def record_assessment_failure(
        self,
        api,
        event_id,
        error_message,
    ):
        if self.failure_error:
            raise self.failure_error

        self.failure_event_id = event_id
        self.failure_message = error_message

        return {
            "status": "Failed",
            "ignored": False,
        }

    def close(self):
        self.closed = True


class FakeFoundryClient:

    def __init__(self):
        self.agent_name = "test-assessment-agent"
        self.agent_version = "1"
        self.result = valid_assessment_result()
        self.error = None
        self.received_input = None
        self.closed = False

    def assess(self, assessment_input):
        self.received_input = assessment_input

        if self.error:
            raise self.error

        return self.result

    def close(self):
        self.closed = True


class TestAssessmentOrchestrator(unittest.TestCase):

    def setUp(self):
        self.consumer = FakeConsumer()
        self.foundry = FakeFoundryClient()

        self.orchestrator = AssessmentOrchestrator(
            consumer=self.consumer,
            foundry_client=self.foundry,
        )

        self.message_body = json.dumps(
            valid_event()
        ).encode("utf-8")

    def tearDown(self):
        self.orchestrator.close()

    def test_prepares_assessment_input(self):
        result = self.orchestrator.prepare_assessment(
            self.message_body
        )

        self.assertEqual(
            result["event"]["event_id"],
            EVENT_ID,
        )

        self.assertEqual(
            result["case"]["case_id"],
            CASE_ID,
        )

        self.assertEqual(
            result["assignment"]["assignment_id"],
            ASSIGNMENT_ID,
        )

        self.assertEqual(
            result["documents"][0]["content"],
            b"synthetic pdf",
        )

        self.assertTrue(self.consumer.api.entered)
        self.assertTrue(self.consumer.api.exited)

    def test_processes_and_submits_assessment(self):
        response = self.orchestrator.process_assessment(
            self.message_body
        )

        self.assertEqual(response["status"], "Completed")

        self.assertEqual(
            self.foundry.received_input["event"]["event_id"],
            EVENT_ID,
        )

        submitted = self.consumer.submitted_result

        self.assertEqual(submitted["event_id"], EVENT_ID)
        self.assertEqual(submitted["case_id"], CASE_ID)
        self.assertEqual(
            submitted["assignment_id"],
            ASSIGNMENT_ID,
        )

        self.assertEqual(
            submitted["result"],
            valid_assessment_result(),
        )

        self.assertEqual(
            submitted["agent_name"],
            "test-assessment-agent",
        )

        self.assertEqual(
            submitted["agent_version"],
            "1",
        )

        self.assertIsNone(self.consumer.failure_message)

    def test_reports_foundry_failure_and_reraises(self):
        self.foundry.error = RuntimeError(
            "Synthetic Foundry failure"
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Synthetic Foundry failure",
        ):
            self.orchestrator.process_assessment(
                self.message_body
            )

        self.assertEqual(
            self.consumer.failure_event_id,
            EVENT_ID,
        )

        self.assertEqual(
            self.consumer.failure_message,
            "Foundry assessment failed: RuntimeError",
        )

        self.assertIsNone(
            self.consumer.submitted_result
        )

    def test_foundry_failure_reporting_error_does_not_mask_original(self):
        self.foundry.error = RuntimeError(
            "Original Foundry failure"
        )

        self.consumer.failure_error = RuntimeError(
            "Synthetic API failure"
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Original Foundry failure",
        ):
            self.orchestrator.process_assessment(
                self.message_body
            )

    def test_submission_failure_propagates_without_failure_record(self):
        self.consumer.submission_error = RuntimeError(
            "Synthetic result API failure"
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Synthetic result API failure",
        ):
            self.orchestrator.process_assessment(
                self.message_body
            )

        self.assertIsNone(
            self.consumer.failure_message
        )

    def test_rejects_invalid_foundry_result(self):
        self.foundry.result = []

        with self.assertRaises(ValueError):
            self.orchestrator.process_assessment(
                self.message_body
            )

        self.assertIsNone(
            self.consumer.submitted_result
        )

    def test_does_not_close_injected_clients(self):
        self.orchestrator.close()

        self.assertFalse(self.consumer.closed)
        self.assertFalse(self.foundry.closed)

    def test_closes_consumer_when_foundry_cleanup_fails(self):
        consumer = MagicMock()
        foundry_client = MagicMock()

        foundry_client.close.side_effect = RuntimeError(
            "Synthetic Foundry cleanup failure"
        )

        orchestrator = AssessmentOrchestrator.__new__(
            AssessmentOrchestrator
        )
        orchestrator._owns_foundry_client = True
        orchestrator._owns_consumer = True
        orchestrator.foundry_client = foundry_client
        orchestrator.consumer = consumer

        orchestrator.close()

        foundry_client.close.assert_called_once_with()
        consumer.close.assert_called_once_with()

    def test_does_not_propagate_consumer_cleanup_failure(self):
        consumer = MagicMock()
        foundry_client = MagicMock()

        consumer.close.side_effect = RuntimeError(
            "Synthetic consumer cleanup failure"
        )

        orchestrator = AssessmentOrchestrator.__new__(
            AssessmentOrchestrator
        )
        orchestrator._owns_foundry_client = True
        orchestrator._owns_consumer = True
        orchestrator.foundry_client = foundry_client
        orchestrator.consumer = consumer

        orchestrator.close()

        foundry_client.close.assert_called_once_with()
        consumer.close.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
