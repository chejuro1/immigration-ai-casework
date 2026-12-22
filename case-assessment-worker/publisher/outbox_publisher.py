import json
import logging
import os

import httpx
from azure.identity import DefaultAzureCredential
from azure.servicebus import ServiceBusClient, ServiceBusMessage


API_SCOPE = "api://26de6405-2d07-4010-835e-6b2f81d97301/.default"


def publish_outbox_events():
    api_base_url = os.environ["CASE_API_BASE_URL"].rstrip("/")
    servicebus_namespace = os.environ["SERVICEBUS_NAMESPACE"]
    servicebus_queue_name = os.environ["SERVICEBUS_QUEUE_NAME"]

    credential = DefaultAzureCredential()

    try:
        token = credential.get_token(API_SCOPE).token
        headers = {"Authorization": f"Bearer {token}"}

        with httpx.Client(
            base_url=api_base_url,
            headers=headers,
            timeout=30.0,
        ) as api:
            response = api.post(
                "/internal/outbox/claim",
                json={"batch_size": 20},
            )
            if response.status_code >= 400:
                logging.error("Outbox claim rejected: status=%s body=%s", response.status_code, response.text[:1000])

            response.raise_for_status()

            result = response.json()
            lease_id = result["lease_id"]
            events = result["events"]

            if not events:
                logging.info("No pending outbox events.")
                return

            with ServiceBusClient(
                fully_qualified_namespace=servicebus_namespace,
                credential=credential,
            ) as servicebus:
                with servicebus.get_queue_sender(
                    queue_name=servicebus_queue_name
                ) as sender:
                    for event in events:
                        event_id = event["event_id"]

                        try:
                            message = ServiceBusMessage(
                                json.dumps(event),
                                message_id=event_id,
                                content_type="application/json",
                                subject=event["event_type"],
                            )
                            sender.send_messages(message)

                            api.post(
                                f"/internal/outbox/{event_id}/published",
                                json={"lease_id": lease_id},
                            ).raise_for_status()

                            logging.info("Published event %s", event_id)

                        except Exception as exc:
                            logging.exception(
                                "Failed to publish event %s", event_id
                            )
                            try:
                                api.post(
                                    f"/internal/outbox/{event_id}/failed",
                                    json={
                                        "lease_id": lease_id,
                                        "error_message": str(exc)[:4000],
                                    },
                                ).raise_for_status()
                            except Exception:
                                logging.exception(
                                    "Could not record failure for %s",
                                    event_id,
                                )
    finally:
        credential.close()
