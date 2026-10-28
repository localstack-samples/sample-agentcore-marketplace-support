"""Lambda entry points for AgentCore Gateway targets.

The Gateway invokes the Lambda with the tool arguments as the event and puts
the tool name in the client context.
"""

import logging
from collections.abc import Callable
from functools import cache

from stacklift import aws
from stacklift.clock import utc_now
from stacklift.rules import load_rules
from stacklift.tools.catalog import TOOLS, Tool
from stacklift.tools.context import ToolContext, bind_ticket
from stacklift.tools.knowledge import PolicyIndex, chunk_markdown, search_policies
from stacklift.tools.runner import ToolRunner

logging.getLogger().setLevel(logging.INFO)

LambdaHandler = Callable[[dict, object], dict]
LABEL_LINK_SECONDS = 24 * 3600


def serve(*targets: str) -> LambdaHandler:
    tools = {name: tool for name, tool in TOOLS.items() if tool.target in targets}
    return _handler(ToolRunner(tools, _context_for))


def serve_knowledge() -> LambdaHandler:
    def search(_context: ToolContext, args) -> object:
        return search_policies(_policy_index(), args)

    tools = {"search_policies": Tool("knowledge", search, read_only=True)}
    return _handler(ToolRunner(tools, _context_for))


def _handler(runner: ToolRunner) -> LambdaHandler:
    def handler(event: dict, context) -> dict:
        return runner.run(_tool_name(context), event)

    return handler


def _tool_name(context) -> str:
    return context.client_context.custom["bedrockAgentCoreToolName"]


def _context_for(ticket_id: str, read_only: bool) -> ToolContext:
    store = aws.store()
    ticket, customer = bind_ticket(store, ticket_id, read_only)
    rules = load_rules(aws.client("ssm"), aws.setting("RULES_PATH"))
    return ToolContext(store, rules, utc_now(), ticket, customer, _save_label)


def _save_label(rma_id: str, text: str) -> str:
    s3, bucket, key = aws.client("s3"), aws.setting("LABELS_BUCKET"), f"labels/{rma_id}.txt"
    s3.put_object(Bucket=bucket, Key=key, Body=text.encode(), ContentType="text/plain")
    return s3.generate_presigned_url(
        "get_object", Params={"Bucket": bucket, "Key": key}, ExpiresIn=LABEL_LINK_SECONDS
    )


@cache
def _policy_index() -> PolicyIndex:
    s3, bucket = aws.client("s3"), aws.setting("POLICIES_BUCKET")
    chunks = []
    listing = s3.list_objects_v2(Bucket=bucket, Prefix="policies/")
    for entry in listing.get("Contents", []):
        doc_id = entry["Key"].removeprefix("policies/")
        body = s3.get_object(Bucket=bucket, Key=entry["Key"])["Body"].read().decode()
        chunks.extend(chunk_markdown(doc_id, body))
    return PolicyIndex(chunks)
