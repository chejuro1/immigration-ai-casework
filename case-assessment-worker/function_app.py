
import logging

import azure.functions as func

from consumer.assessment_orchestrator import AssessmentOrchestrator
from publisher.outbox_publisher import publish_outbox_events


app = func.FunctionApp()


# ============================================================
# Transactional outbox publisher
# Existing implementation — preserve its schedule and behavior.
# ============================================================

@app.timer_trigger(
    schedule="0 */1 * * * *",
    arg_name="timer",
    run_on_startup=False,
    use_monitor=True,
)
def publish_case_assessment_events(timer: func.TimerRequest):
    if timer.past_due:
        logging.warning("Outbox publisher timer invocation is past due.")

    logging.info("Starting transactional outbox publisher.")
    publish_outbox_events()


# ============================================================
# Case assessment Service Bus consumer
# ============================================================

@app.service_bus_queue_trigger(
    arg_name="message",
    connection="SERVICEBUS_TRIGGER",
    queue_name="%SERVICEBUS_QUEUE_NAME%",
    auto_complete_messages=True,
)
def process_case_assessment_message(
    message: func.ServiceBusMessage,
):
    logging.info("Received case assessment Service Bus message.")

    orchestrator = None

    try:
        message_body = message.get_body()

        orchestrator = AssessmentOrchestrator()

        result = orchestrator.process_assessment(message_body)

        logging.info(
            "Case assessment message processed successfully. Status: %s",
            result.get("status", "unknown"),
        )

    except Exception:
        logging.exception(
            "Case assessment message processing failed. "
            "The exception will propagate for Service Bus retry."
        )
        raise

    finally:
        if orchestrator is not None:
            try:
                orchestrator.close()
            except Exception:
                logging.exception(
                    "Unexpected error while closing the assessment "
                    "orchestrator. Cleanup failure will not replace "
                    "the processing result."
                )
