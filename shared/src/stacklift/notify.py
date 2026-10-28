"""Ticket notifications on one SNS topic. The audience attribute lets subscribers filter."""

import json
from typing import Any

TEAM_OUTCOMES = frozenset({"PENDING_APPROVAL", "ESCALATED"})
CUSTOMER_OUTCOMES = frozenset({"RESOLVED"})


class Notifier:
    def __init__(self, sns_client, topic_arn: str):
        self._sns = sns_client
        self._topic_arn = topic_arn

    def publish(self, audience: str, ticket: dict[str, Any], summary: str) -> str:
        message = {
            "ticket_id": ticket["ticket_id"],
            "display_id": ticket.get("display_id", ""),
            "status": ticket["status"],
            "summary": summary,
        }
        response = self._sns.publish(
            TopicArn=self._topic_arn,
            Subject=f"StackLift ticket {message['display_id']}: {ticket['status']}",
            Message=json.dumps(message),
            MessageAttributes={"audience": {"DataType": "String", "StringValue": audience}},
        )
        return response["MessageId"]


def audience_for(status: str) -> str:
    """Return 'team', 'customer' or '' when the status needs no notification."""
    if status in TEAM_OUTCOMES:
        return "team"
    if status in CUSTOMER_OUTCOMES:
        return "customer"
    return ""
