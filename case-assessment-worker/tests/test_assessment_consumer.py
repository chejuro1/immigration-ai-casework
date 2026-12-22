
import json
import unittest
from urllib.parse import quote
from uuid import uuid4

from consumer.assessment_consumer import (
    validate_assessment_event,
    AssessmentConsumer,
)


EVENT_ID = str(uuid4())
CASE_ID = str(uuid4())


def valid_event():
    return {
        "event_id": EVENT_ID,
        "case_id": CASE_ID,
        "event_type": "CASE_ASSESSMENT_REQUESTED",
        "payload": {
            "case_id": CASE_ID,
            "case_number": "IMM-1001",
            "assignment_id": "12",
            "assigned_user_id": "user-123",
            "assigned_by": "admin-123",
        },
        "attempts": 1,
    }


class FakeResponse:

    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        return None

    def json(self):
        return self.data


class FakeApi:

    def __init__(self, response):
        self.response = response
        self.requested_path = None
        self.requested_json = None

    def get(self, path):
        self.requested_path = path
        return self.response

    def post(self, path, json=None):
        self.requested_path = path
        self.requested_json = json
        return self.response


class TestAssessmentEventValidation(unittest.TestCase):

    def test_valid_event(self):
        body = json.dumps(valid_event()).encode("utf-8")

        result = validate_assessment_event(body)

        self.assertEqual(result["event_id"], EVENT_ID)
        self.assertEqual(result["case_id"], CASE_ID)
        self.assertEqual(
            result["event_type"],
            "CASE_ASSESSMENT_REQUESTED",
        )
        self.assertEqual(
            result["payload"]["assignment_id"],
            12,
        )
        self.assertEqual(
            result["payload"]["case_number"],
            "IMM-1001",
        )

    def test_rejects_unsupported_event_type(self):
        event = valid_event()
        event["event_type"] = "UNSUPPORTED_EVENT"

        with self.assertRaises(ValueError):
            validate_assessment_event(
                json.dumps(event).encode("utf-8")
            )

    def test_rejects_mismatched_case_id(self):
        event = valid_event()
        event["payload"]["case_id"] = str(uuid4())

        with self.assertRaises(ValueError):
            validate_assessment_event(
                json.dumps(event).encode("utf-8")
            )

    def test_rejects_invalid_assignment_id(self):
        event = valid_event()
        event["payload"]["assignment_id"] = "0"

        with self.assertRaises(ValueError):
            validate_assessment_event(
                json.dumps(event).encode("utf-8")
            )

    def test_rejects_blank_case_number(self):
        event = valid_event()
        event["payload"]["case_number"] = "   "

        with self.assertRaises(ValueError):
            validate_assessment_event(
                json.dumps(event).encode("utf-8")
            )

    def test_rejects_invalid_json(self):
        with self.assertRaises(ValueError):
            validate_assessment_event(b"not-json")


class TestAssessmentEventContext(unittest.TestCase):

    def setUp(self):
        self.context = {
            "event_id": EVENT_ID,
            "event_type": "CASE_ASSESSMENT_REQUESTED",
            "case": {
                "case_id": CASE_ID,
                "case_number": "IMM-1001",
            },
            "assignment": {
                "assignment_id": 12,
            },
            "documents": [],
        }

    def test_gets_event_context(self):
        api = FakeApi(FakeResponse(self.context))

        consumer = AssessmentConsumer.__new__(
            AssessmentConsumer
        )

        result = consumer.get_event_context(
            api,
            EVENT_ID,
        )

        self.assertEqual(result, self.context)
        self.assertEqual(
            api.requested_path,
            f"/internal/assessment/events/{EVENT_ID}",
        )

    def test_rejects_mismatched_event_id(self):
        self.context["event_id"] = str(uuid4())
        api = FakeApi(FakeResponse(self.context))

        consumer = AssessmentConsumer.__new__(
            AssessmentConsumer
        )

        with self.assertRaises(ValueError):
            consumer.get_event_context(api, EVENT_ID)

    def test_rejects_unexpected_event_type(self):
        self.context["event_type"] = "OTHER_EVENT"
        api = FakeApi(FakeResponse(self.context))

        consumer = AssessmentConsumer.__new__(
            AssessmentConsumer
        )

        with self.assertRaises(ValueError):
            consumer.get_event_context(api, EVENT_ID)

    def test_rejects_invalid_documents(self):
        self.context["documents"] = {}
        api = FakeApi(FakeResponse(self.context))

        consumer = AssessmentConsumer.__new__(
            AssessmentConsumer
        )

        with self.assertRaises(ValueError):
            consumer.get_event_context(api, EVENT_ID)


class TestDocumentRetrieval(unittest.TestCase):

    def setUp(self):
        self.event_id = str(uuid4())
        self.case_id = str(uuid4())
        self.document_id = str(uuid4())

        self.content = b"synthetic document content"
        self.file_name = "test-document.pdf"
        self.content_type = "application/pdf"

        self.document = {
            "document_id": self.document_id,
            "file_name": self.file_name,
            "content_type": self.content_type,
            "file_size": len(self.content),
        }

        self.headers = {
            "content-type": self.content_type,
            "content-disposition": (
                "attachment; filename*=UTF-8''"
                f"{quote(self.file_name, safe='')}"
            ),
            "content-length": str(len(self.content)),
        }

        self.consumer = AssessmentConsumer.__new__(
            AssessmentConsumer
        )

    def create_api(self, content=None, headers=None):

        class DocumentResponse:

            def __init__(self, response_content, response_headers):
                self.content = response_content
                self.headers = response_headers

            def raise_for_status(self):
                return None

        class DocumentApi:

            def __init__(self):
                self.requested_path = None

            def get(inner_self, path):
                inner_self.requested_path = path

                return DocumentResponse(
                    self.content if content is None else content,
                    self.headers if headers is None else headers,
                )

        return DocumentApi()

    def download(self, api=None, document=None):
        if api is None:
            api = self.create_api()

        if document is None:
            document = self.document

        return self.consumer.get_document_content(
            api,
            self.event_id,
            self.case_id,
            document,
        )

    def test_downloads_document_through_api(self):
        api = self.create_api()

        result = self.download(api=api)

        self.assertEqual(result, self.content)

        self.assertEqual(
            api.requested_path,
            (
                "/internal/assessment/events/"
                f"{self.event_id}/cases/{self.case_id}"
                f"/documents/{self.document_id}"
            ),
        )

    def test_rejects_invalid_document_identifiers(self):
        with self.assertRaises(ValueError):
            self.consumer.get_document_content(
                None,
                "invalid-event",
                self.case_id,
                self.document,
            )

    def test_rejects_invalid_document_metadata(self):
        document = dict(self.document)
        document.pop("file_name")

        with self.assertRaises(ValueError):
            self.download(document=document)

    def test_rejects_empty_document(self):
        api = self.create_api(content=b"")

        with self.assertRaises(ValueError):
            self.download(api=api)

    def test_rejects_filename_mismatch(self):
        headers = dict(self.headers)
        headers["content-disposition"] = (
            "attachment; filename*=UTF-8''wrong-file.pdf"
        )

        api = self.create_api(headers=headers)

        with self.assertRaises(ValueError):
            self.download(api=api)

    def test_rejects_content_type_mismatch(self):
        headers = dict(self.headers)
        headers["content-type"] = "text/plain"

        api = self.create_api(headers=headers)

        with self.assertRaises(ValueError):
            self.download(api=api)

    def test_rejects_file_size_mismatch(self):
        document = dict(self.document)
        document["file_size"] = len(self.content) + 10

        with self.assertRaises(ValueError):
            self.download(document=document)

    def test_rejects_http_content_length_mismatch(self):
        headers = dict(self.headers)
        headers["content-length"] = "999"

        api = self.create_api(headers=headers)

        with self.assertRaises(ValueError):
            self.download(api=api)


class TestAssessmentResultSubmission(unittest.TestCase):

    def setUp(self):
        self.consumer = AssessmentConsumer.__new__(
            AssessmentConsumer
        )

        self.result = {
            "event_id": EVENT_ID,
            "case_id": CASE_ID,
            "assignment_id": 12,
            "result": {
                "overall_assessment": "Further review required",
                "findings": [],
            },
            "agent_name": "test-assessment-agent",
            "agent_version": "1",
        }

        self.api = FakeApi(
            FakeResponse({
                "assessment_id": str(uuid4()),
                "status": "Completed",
                "duplicate": False,
            })
        )

    def test_submits_assessment_result(self):
        response = self.consumer.submit_assessment_result(
            self.api,
            self.result,
        )

        self.assertEqual(response["status"], "Completed")
        self.assertEqual(
            self.api.requested_path,
            "/internal/assessment/results",
        )
        self.assertEqual(
            self.api.requested_json,
            self.result,
        )

    def test_rejects_empty_assessment_result(self):
        with self.assertRaises(ValueError):
            self.consumer.submit_assessment_result(
                self.api,
                {},
            )

    def test_rejects_non_object_assessment_result(self):
        with self.assertRaises(ValueError):
            self.consumer.submit_assessment_result(
                self.api,
                [],
            )

    def test_rejects_non_object_api_response(self):
        api = FakeApi(FakeResponse([]))

        with self.assertRaises(ValueError):
            self.consumer.submit_assessment_result(
                api,
                self.result,
            )


class TestAssessmentFailureReporting(unittest.TestCase):

    def setUp(self):
        self.consumer = AssessmentConsumer.__new__(
            AssessmentConsumer
        )

        self.api = FakeApi(
            FakeResponse({
                "assessment_id": str(uuid4()),
                "status": "Failed",
                "ignored": False,
            })
        )

    def test_records_assessment_failure(self):
        message = "Foundry assessment request failed"

        response = self.consumer.record_assessment_failure(
            self.api,
            EVENT_ID,
            message,
        )

        self.assertEqual(response["status"], "Failed")
        self.assertEqual(
            self.api.requested_path,
            f"/internal/assessment/events/{EVENT_ID}/failed",
        )
        self.assertEqual(
            self.api.requested_json,
            {"error_message": message},
        )

    def test_rejects_invalid_event_id(self):
        with self.assertRaises(ValueError):
            self.consumer.record_assessment_failure(
                self.api,
                "invalid-event-id",
                "Assessment failed",
            )

    def test_rejects_blank_error_message(self):
        with self.assertRaises(ValueError):
            self.consumer.record_assessment_failure(
                self.api,
                EVENT_ID,
                "   ",
            )

    def test_truncates_error_message_to_api_limit(self):
        message = "x" * 5000

        self.consumer.record_assessment_failure(
            self.api,
            EVENT_ID,
            message,
        )

        self.assertEqual(
            len(self.api.requested_json["error_message"]),
            4000,
        )

    def test_rejects_non_object_api_response(self):
        api = FakeApi(FakeResponse([]))

        with self.assertRaises(ValueError):
            self.consumer.record_assessment_failure(
                api,
                EVENT_ID,
                "Assessment failed",
            )


if __name__ == "__main__":
    unittest.main()
