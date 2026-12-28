
import unittest
from unittest.mock import MagicMock, patch

import function_app


class TestAssessmentServiceBusTrigger(unittest.TestCase):

    @patch("function_app.AssessmentOrchestrator")
    def test_processes_message_successfully(
        self,
        orchestrator_class,
    ):
        message = MagicMock()
        message.get_body.return_value = b'{"event_id":"test-event"}'

        orchestrator = orchestrator_class.return_value
        orchestrator.process_assessment.return_value = {
            "status": "completed"
        }

        function_app.process_case_assessment_message(message)

        message.get_body.assert_called_once_with()
        orchestrator.process_assessment.assert_called_once_with(
            b'{"event_id":"test-event"}'
        )
        orchestrator.close.assert_called_once_with()

    @patch("function_app.AssessmentOrchestrator")
    def test_propagates_processing_failure(
        self,
        orchestrator_class,
    ):
        message = MagicMock()
        message.get_body.return_value = b'{"event_id":"test-event"}'

        orchestrator = orchestrator_class.return_value
        orchestrator.process_assessment.side_effect = RuntimeError(
            "Synthetic processing failure"
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Synthetic processing failure",
        ):
            function_app.process_case_assessment_message(message)

        orchestrator.process_assessment.assert_called_once()
        orchestrator.close.assert_called_once_with()

    @patch("function_app.AssessmentOrchestrator")
    def test_closes_orchestrator_when_processing_fails(
        self,
        orchestrator_class,
    ):
        message = MagicMock()
        message.get_body.return_value = b"synthetic message"

        orchestrator = orchestrator_class.return_value
        orchestrator.process_assessment.side_effect = ValueError(
            "Synthetic validation failure"
        )

        with self.assertRaises(ValueError):
            function_app.process_case_assessment_message(message)

        orchestrator.close.assert_called_once_with()

    @patch("function_app.AssessmentOrchestrator")
    def test_cleanup_failure_does_not_mask_processing_failure(
        self,
        orchestrator_class,
    ):
        message = MagicMock()
        message.get_body.return_value = b"synthetic message"

        orchestrator = orchestrator_class.return_value

        orchestrator.process_assessment.side_effect = RuntimeError(
            "Original processing failure"
        )

        orchestrator.close.side_effect = RuntimeError(
            "Synthetic cleanup failure"
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Original processing failure",
        ):
            function_app.process_case_assessment_message(message)

        orchestrator.process_assessment.assert_called_once()
        orchestrator.close.assert_called_once_with()

    @patch("function_app.AssessmentOrchestrator")
    def test_does_not_create_orchestrator_if_body_read_fails(
        self,
        orchestrator_class,
    ):
        message = MagicMock()
        message.get_body.side_effect = RuntimeError(
            "Synthetic message read failure"
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Synthetic message read failure",
        ):
            function_app.process_case_assessment_message(message)

        orchestrator_class.assert_not_called()


class TestFunctionRegistration(unittest.TestCase):

    def test_both_functions_are_registered(self):
        functions = function_app.app.get_functions()

        function_names = {
            function.get_function_name()
            for function in functions
        }

        self.assertEqual(
            function_names,
            {
                "publish_case_assessment_events",
                "process_case_assessment_message",
            },
        )


if __name__ == "__main__":
    unittest.main()
