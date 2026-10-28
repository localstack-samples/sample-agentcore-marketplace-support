from types import SimpleNamespace

from support_agent.config import Settings
from support_agent.request import TurnRequest
from support_agent.specialist import specialist_envelope
from support_agent.turn import RemoteTool, Turn, TurnDependencies


def result(tool: str, status: str, code: str = "", approval_id: str = "") -> dict:
    return {
        "type": "tool.result",
        "tool": tool,
        "status": status,
        "code": code,
        "approval_id": approval_id,
    }


def test_envelope_reports_the_most_binding_result():
    results = [
        result("check_return_eligibility", "OK"),
        result("issue_refund", "REQUIRES_APPROVAL", "AUTO_REFUND_LIMIT", "A-1"),
    ]
    envelope = specialist_envelope("Needs approval A-1.", results)
    assert (envelope["status"], envelope["data"]["approval_id"]) == ("REQUIRES_APPROVAL", "A-1")
    assert envelope["data"]["actions"][1] == "issue_refund: REQUIRES_APPROVAL AUTO_REFUND_LIMIT"


def test_escalation_outranks_everything_and_no_tools_means_ok():
    results = [result("issue_refund", "REFUNDED"), result("issue_refund", "ESCALATE_REQUIRED", "X")]
    assert specialist_envelope("", results)["status"] == "ESCALATE_REQUIRED"
    assert specialist_envelope("Nothing to do.", [])["status"] == "OK"


def tool(name: str):
    return SimpleNamespace(name=name, description=name, input_schema={"type": "object"})


def turn(kind: str, remote: tuple) -> Turn:
    settings = Settings(
        "m", "u", "s", "g", "t", "c", "cs", "scope", "mem", 30, 12, False, "triage", ""
    )
    deps = TurnDependencies(
        settings, model=None, memory=None, open_gateway=None, remote_tools=remote
    )
    ticket = {
        "ticket_id": "T-1",
        "display_id": "T-1",
        "customer_id": "C-1",
        "customer_first_name": "Asha",
        "status": "AGENT_WORKING",
    }
    return Turn(TurnRequest.model_validate({"kind": kind, "ticket": ticket}), deps)


LISTED = [tool("orders___get_order"), tool("returns___issue_refund")]
REMOTE = (
    RemoteTool(
        client=None,
        tool=tool("specialist___ask_returns_specialist"),
        replaces=frozenset({"issue_refund"}),
    ),
)


def test_the_specialist_replaces_the_tools_it_owns():
    current = turn("customer_message", REMOTE)
    names = [t.tool_name for t in current._gateway_tools(None, LISTED, False, REMOTE)]
    names += [t.tool_name for t in current._remote_tools(REMOTE)]
    assert names == ["get_order", "ask_returns_specialist"]


def test_without_a_specialist_every_gateway_tool_stays():
    current = turn("customer_message", ())
    names = [t.tool_name for t in current._gateway_tools(None, LISTED, False, ())]
    assert names == ["get_order", "issue_refund"]
