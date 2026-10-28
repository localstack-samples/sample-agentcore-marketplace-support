"""Context binding: the model never sees or chooses the ticket.

Every Gateway tool requires ticket_id. The model gets the same tools without
that field, and agent code adds the ticket of the current invocation on each
call. A prompt cannot make a tool act on another customer's ticket.
"""

import copy
import json
import logging
import time
from typing import Any, Protocol

from strands.tools.tools import PythonAgentTool

from support_agent.trace import TraceRecorder

logger = logging.getLogger(__name__)

BOUND_ARGUMENT = "ticket_id"
TARGET_SEPARATOR = "___"
READ_ONLY_TOOLS = frozenset(
    {
        "get_customer_orders",
        "get_order",
        "check_return_eligibility",
        "check_guarantee_eligibility",
        "search_policies",
        "get_support_context",
    }
)
GUARDRAIL_STATUSES = frozenset({"REQUIRES_APPROVAL", "ESCALATE_REQUIRED", "NOT_ALLOWED"})
EXTRA_CALLS_BEFORE_STOP = 2


class ToolGateway(Protocol):
    async def call(self, name: str, arguments: dict) -> str: ...


class BoundToolset:
    def __init__(
        self, gateway: ToolGateway, ticket_id: str, recorder: TraceRecorder, max_calls: int
    ):
        self._gateway = gateway
        self._ticket_id = ticket_id
        self._recorder = recorder
        self._max_calls = max_calls
        self._calls = 0

    def all_tools(self, listed: list) -> list[PythonAgentTool]:
        return [self._bind(tool) for tool in listed]

    def read_only_tools(self, listed: list) -> list[PythonAgentTool]:
        return [self._bind(tool) for tool in listed if model_name(tool.name) in READ_ONLY_TOOLS]

    def _bind(self, gateway_tool) -> PythonAgentTool:
        name = model_name(gateway_tool.name)
        tool_spec = {
            "name": name,
            "description": gateway_tool.description or name,
            "inputSchema": {"json": unbound_schema(gateway_tool.input_schema)},
        }

        async def call(tool_use: dict, **state: Any) -> dict:
            return await self._call(gateway_tool.name, tool_use, state)

        return PythonAgentTool(name, tool_spec, call)

    async def _call(self, gateway_name: str, tool_use: dict, state: dict) -> dict:
        self._calls += 1
        if self._calls > self._max_calls:
            return self._over_budget(tool_use, state)
        visible_args = {k: v for k, v in tool_use["input"].items() if k != BOUND_ARGUMENT}
        name = model_name(gateway_name)
        self._recorder.emit("tool.call", tool=name, args=visible_args)
        started = time.monotonic()
        text = await self._call_gateway(
            gateway_name, {**visible_args, BOUND_ARGUMENT: self._ticket_id}
        )
        self._record_result(name, text, time.monotonic() - started)
        return tool_result(tool_use, "success", text)

    async def _call_gateway(self, gateway_name: str, arguments: dict) -> str:
        try:
            return await self._gateway.call(gateway_name, arguments)
        except Exception as error:
            logger.exception("gateway call %s failed", gateway_name)
            message = f"The tool could not be reached ({type(error).__name__}). Try once more."
            return json.dumps({"status": "ERROR", "code": "GATEWAY", "message_for_agent": message})

    def _record_result(self, name: str, text: str, seconds: float) -> None:
        envelope = parse_envelope(text)
        status, code = envelope.get("status", "ERROR"), envelope.get("code", "")
        self._recorder.emit(
            "tool.result",
            tool=name,
            status=status,
            code=code,
            approval_id=envelope.get("data", {}).get("approval_id", ""),
            summary=envelope.get("message_for_agent", "")[:300],
            latency_ms=round(seconds * 1000),
        )
        if status in GUARDRAIL_STATUSES:
            self._recorder.emit(
                "guardrail", tool=name, code=code, detail=envelope.get("message_for_agent", "")
            )

    def _over_budget(self, tool_use: dict, state: dict) -> dict:
        if self._calls > self._max_calls + EXTRA_CALLS_BEFORE_STOP:
            state["agent"].cancel()
        return tool_result(tool_use, "error", "Tool limit reached. Call finish_turn now.")


def model_name(gateway_name: str) -> str:
    return gateway_name.rsplit(TARGET_SEPARATOR, 1)[-1]


def unbound_schema(input_schema: dict) -> dict:
    schema = copy.deepcopy(input_schema)
    schema.get("properties", {}).pop(BOUND_ARGUMENT, None)
    schema["required"] = [name for name in schema.get("required", []) if name != BOUND_ARGUMENT]
    return schema


def parse_envelope(text: str) -> dict:
    try:
        envelope = json.loads(text)
    except json.JSONDecodeError:
        return {"status": "ERROR", "message_for_agent": text}
    return envelope if isinstance(envelope, dict) else {"status": "ERROR"}


def tool_result(tool_use: dict, status: str, text: str) -> dict:
    return {"toolUseId": tool_use["toolUseId"], "status": status, "content": [{"text": text}]}
