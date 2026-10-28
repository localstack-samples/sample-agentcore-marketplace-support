import logging
import os

import boto3

from stacklift import aws
from stacklift.agent_runtime import AgentRuntime
from stacklift.clock import utc_now
from stacklift.closer import close_quiet_tickets
from stacklift.rules import load_rules

logger = logging.getLogger()
logger.setLevel(logging.INFO)


def handler(event: dict, context) -> dict:
    rules = load_rules(aws.client("ssm"), aws.setting("RULES_PATH"))
    closed = close_quiet_tickets(
        aws.store(), rules.auto_close_after_hours, utc_now(), _stop_session
    )
    logger.info("closed %d tickets", closed)
    return {"closed": closed}


def _stop_session(ticket_id: str) -> None:
    runtime = AgentRuntime(
        boto3.client("bedrock-agentcore"),
        aws.setting("AGENT_RUNTIME_ARN"),
        stop_sessions=os.environ.get("FEATURE_STOP_SESSION") == "true",
    )
    try:
        runtime.stop_session(ticket_id)
    except Exception:
        logger.info("no running session to stop for %s", ticket_id)
