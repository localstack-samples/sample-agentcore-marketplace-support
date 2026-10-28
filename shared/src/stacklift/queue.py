"""The FIFO work queue. One message group per ticket keeps each ticket's turns in order."""

import json
from typing import Any


class WorkQueue:
    def __init__(self, sqs_client, queue_url: str):
        self._sqs = sqs_client
        self._url = queue_url

    def enqueue(self, ticket_id: str, kind: str, ref: dict[str, Any]) -> None:
        ref_value = next(iter(ref.values()), "none")
        self._sqs.send_message(
            QueueUrl=self._url,
            MessageBody=json.dumps({"ticket_id": ticket_id, "kind": kind, "ref": ref}),
            MessageGroupId=ticket_id,
            MessageDeduplicationId=f"{kind}:{ticket_id}:{ref_value}",
        )
