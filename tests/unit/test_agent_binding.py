import asyncio
import json
from types import SimpleNamespace

from support_agent.binding import BoundToolset, unbound_schema
from support_agent.trace import TraceRecorder

SCHEMA = {
    "type": "object",
    "properties": {"ticket_id": {"type": "string"}, "order_id": {"type": "string"}},
    "required": ["ticket_id", "order_id"],
}


class FakeGateway:
    def __init__(self, reply: dict):
        self.reply = reply
        self.calls: list[tuple[str, dict]] = []

    async def call(self, name: str, arguments: dict) -> str:
        self.calls.append((name, arguments))
        return json.dumps(self.reply)


class FakeAgent:
    def __init__(self):
        self.cancelled = False

    def cancel(self, **_kwargs):
        self.cancelled = True


def gateway_tool(name: str):
    return SimpleNamespace(name=name, description="d", input_schema=SCHEMA)


def call(tool, tool_input: dict, agent=None) -> dict:
    tool_use = {"toolUseId": "u1", "name": tool.tool_name, "input": tool_input}
    return asyncio.run(tool._tool_func(tool_use, agent=agent or FakeAgent()))


def test_ticket_id_is_hidden_from_the_model():
    schema = unbound_schema(SCHEMA)
    assert "ticket_id" not in schema["properties"]
    assert schema["required"] == ["order_id"]
    assert SCHEMA["required"] == ["ticket_id", "order_id"]


def test_calls_carry_the_bound_ticket_even_if_the_model_sends_another():
    gateway = FakeGateway({"status": "OK", "data": {}})
    [tool] = BoundToolset(gateway, "T-mine", TraceRecorder(), 5).all_tools(
        [gateway_tool("orders___get_order")]
    )
    call(tool, {"order_id": "O-1", "ticket_id": "T-other"})
    assert gateway.calls == [("orders___get_order", {"order_id": "O-1", "ticket_id": "T-mine"})]
    assert tool.tool_name == "get_order"


def test_trace_shows_the_call_result_and_guardrail_without_the_ticket():
    reply = {
        "status": "REQUIRES_APPROVAL",
        "code": "AUTO_REFUND_LIMIT",
        "data": {"approval_id": "A-1"},
        "message_for_agent": "needs approval",
    }
    recorder = TraceRecorder()
    [tool] = BoundToolset(FakeGateway(reply), "T-1", recorder, 5).all_tools(
        [gateway_tool("returns___issue_refund")]
    )
    call(tool, {"order_id": "O-1"})
    events = recorder.drain()
    assert [e["type"] for e in events] == ["tool.call", "tool.result", "guardrail"]
    assert events[0]["args"] == {"order_id": "O-1"}
    assert (events[1]["status"], events[1]["approval_id"]) == ("REQUIRES_APPROVAL", "A-1")


def test_read_only_set_drops_tools_that_change_data():
    toolset = BoundToolset(FakeGateway({}), "T-1", TraceRecorder(), 5)
    listed = [gateway_tool("orders___get_order"), gateway_tool("returns___issue_refund")]
    assert [t.tool_name for t in toolset.read_only_tools(listed)] == ["get_order"]


def test_tool_budget_asks_to_finish_and_then_stops_the_agent():
    gateway, agent = FakeGateway({"status": "OK"}), FakeAgent()
    [tool] = BoundToolset(gateway, "T-1", TraceRecorder(), 1).all_tools(
        [gateway_tool("orders___get_order")]
    )
    results = [call(tool, {"order_id": "O-1"}, agent) for _ in range(4)]
    assert [r["status"] for r in results] == ["success", "error", "error", "error"]
    assert len(gateway.calls) == 1
    assert agent.cancelled
