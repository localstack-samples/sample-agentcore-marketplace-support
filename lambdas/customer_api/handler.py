import logging
from functools import cache

from stacklift import aws
from stacklift.api.customer import CustomerDesk
from stacklift.api.http import handle
from stacklift.memory_log import MemoryLog
from stacklift.queue import WorkQueue
from stacklift.rules import BusinessRules, load_rules

logging.getLogger().setLevel(logging.INFO)


def handler(event: dict, context) -> dict:
    return handle(_routes(), event)


@cache
def _routes() -> dict:
    desk = CustomerDesk(
        aws.store(),
        WorkQueue(aws.client("sqs"), aws.setting("WORK_QUEUE_URL")),
        MemoryLog(aws.client("bedrock-agentcore"), aws.setting("MEMORY_ID")),
        _rules,
    )
    return desk.routes()


def _rules() -> BusinessRules:
    return load_rules(aws.client("ssm"), aws.setting("RULES_PATH"))
