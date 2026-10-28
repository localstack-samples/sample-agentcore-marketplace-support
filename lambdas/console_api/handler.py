import logging
from functools import cache

from stacklift import aws
from stacklift.api.console import ConsoleDesk
from stacklift.api.http import handle
from stacklift.memory_log import MemoryLog
from stacklift.notify import Notifier
from stacklift.queue import WorkQueue

logging.getLogger().setLevel(logging.INFO)


def handler(event: dict, context) -> dict:
    return handle(_routes(), event)


@cache
def _routes() -> dict:
    desk = ConsoleDesk(
        aws.store(),
        WorkQueue(aws.client("sqs"), aws.setting("WORK_QUEUE_URL")),
        MemoryLog(aws.client("bedrock-agentcore"), aws.setting("MEMORY_ID")),
        Notifier(aws.client("sns"), aws.setting("NOTIFICATIONS_TOPIC_ARN")),
    )
    return desk.routes()
