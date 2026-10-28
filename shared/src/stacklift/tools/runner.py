"""Runs one tool call and always answers with a result envelope."""

import json
import logging
import time
from collections.abc import Callable

from stacklift.envelope import Status, ToolRefusal, ToolResult
from stacklift.store import StaleWrite
from stacklift.tools.args import ToolArgs
from stacklift.tools.catalog import Tool, short_name
from stacklift.tools.context import ToolContext

logger = logging.getLogger("stacklift.tools")

ContextFactory = Callable[[str, bool], ToolContext]


class ToolRunner:
    def __init__(self, tools: dict[str, Tool], context_for: ContextFactory):
        self._tools = tools
        self._context_for = context_for

    def run(self, gateway_tool_name: str, arguments: dict) -> dict:
        name = short_name(gateway_tool_name)
        started = time.monotonic()
        result = self._result_of(name, arguments)
        _log_call(name, arguments.get("ticket_id", ""), result, time.monotonic() - started)
        return result.to_dict()

    def _result_of(self, name: str, arguments: dict) -> ToolResult:
        if name not in self._tools:
            return ToolResult(Status.ERROR, f"Unknown tool '{name}'.", "UNKNOWN_TOOL")
        tool = self._tools[name]
        try:
            context = self._context_for(str(arguments.get("ticket_id", "")), tool.read_only)
            return tool.handler(context, ToolArgs(arguments))
        except ToolRefusal as refusal:
            return refusal.result
        except StaleWrite:
            message = "The record changed during this call. Look it up again before retrying."
            return ToolResult(Status.NOT_ALLOWED, message, "STATE_CHANGED")
        except Exception:
            logger.exception("tool %s failed", name)
            message = "The tool failed. Try once more, then escalate."
            return ToolResult(Status.ERROR, message, "INTERNAL")


def _log_call(name: str, ticket_id: str, result: ToolResult, seconds: float) -> None:
    line = {
        "event": "tool_call",
        "ticket_id": ticket_id,
        "tool": name,
        "status": result.status.value,
        "code": result.code,
        "latency_ms": round(seconds * 1000),
    }
    logger.info(json.dumps(line))
