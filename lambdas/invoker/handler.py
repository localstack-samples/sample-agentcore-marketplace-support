import json
import logging
import os
from functools import cache

import boto3
from botocore.config import Config

from stacklift import aws
from stacklift.agent_runtime import AgentRuntime
from stacklift.notify import Notifier
from stacklift.turns import TurnFailed, TurnRunner

logging.getLogger().setLevel(logging.INFO)

MAX_RECEIVES = int(os.environ.get("MAX_RECEIVES", "3"))
RETRY_DELAY_SECONDS = 15
# The stream can stay quiet while the model thinks, so allow more than the default 60 s.
STREAM_CONFIG = Config(read_timeout=170, retries={"max_attempts": 2})


def handler(event: dict, context) -> None:
    for record in event["Records"]:
        attempt = int(record["attributes"]["ApproximateReceiveCount"])
        try:
            _runner().handle(json.loads(record["body"]), final_attempt=attempt >= MAX_RECEIVES)
        except TurnFailed:
            _retry_soon(record)
            raise


def _retry_soon(record: dict) -> None:
    """Without this, a failed turn waits for the whole visibility timeout before its retry."""
    aws.client("sqs").change_message_visibility(
        QueueUrl=aws.setting("WORK_QUEUE_URL"),
        ReceiptHandle=record["receiptHandle"],
        VisibilityTimeout=RETRY_DELAY_SECONDS,
    )


@cache
def _runner() -> TurnRunner:
    runtime = AgentRuntime(
        boto3.client("bedrock-agentcore", config=STREAM_CONFIG),
        aws.setting("AGENT_RUNTIME_ARN"),
        stop_sessions=os.environ.get("FEATURE_STOP_SESSION") == "true",
    )
    notifier = Notifier(aws.client("sns"), aws.setting("NOTIFICATIONS_TOPIC_ARN"))
    return TurnRunner(aws.store(), runtime, notifier)
