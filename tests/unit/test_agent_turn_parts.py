from datetime import UTC, datetime, timedelta

import pytest

from support_agent.finish import TurnFinisher
from support_agent.memory import ConversationMemory, as_messages
from support_agent.prompts import system_prompt
from support_agent.request import TurnRequest

BRIEF = {"summary": "s", "category": "refund", "sentiment": "neutral"}


class FakeAgent:
    def __init__(self):
        self.cancel_calls = []

    def cancel(self, **kwargs):
        self.cancel_calls.append(kwargs)


def finish(finisher: TurnFinisher, payload: dict) -> dict:
    tool = finisher.tool()
    return tool._tool_func({"toolUseId": "u", "input": payload}, agent=FakeAgent())


def test_finish_turn_records_a_valid_outcome():
    finisher = TurnFinisher(brief_request=False)
    result = finish(
        finisher, {"outcome": "RESOLVED", "customer_message": "Done!", "approval_id": None}
    )
    assert result["status"] == "success"
    assert finisher.payload.outcome == "RESOLVED"
    assert finisher.payload.approval_id == ""


@pytest.mark.parametrize(
    "payload",
    [
        {"outcome": "ESCALATED", "customer_message": "x"},
        {"outcome": "PENDING_APPROVAL", "customer_message": "x", "brief": BRIEF},
        {"outcome": "DONE", "customer_message": "x"},
        {"outcome": "RESOLVED", "customer_message": ""},
    ],
)
def test_finish_turn_rejects_incomplete_outcomes(payload):
    finisher = TurnFinisher(brief_request=False)
    assert finish(finisher, payload)["status"] == "error"
    assert not finisher.finished


def test_brief_requests_must_escalate():
    finisher = TurnFinisher(brief_request=True)
    assert finish(finisher, {"outcome": "RESOLVED", "customer_message": "x"})["status"] == "error"
    payload = {"outcome": "ESCALATED", "customer_message": "x", "brief": BRIEF}
    assert finish(finisher, payload)["status"] == "success"


def test_memory_turns_become_alternating_messages():
    turns = [
        {"role": "USER", "text": "hi"},
        {"role": "ASSISTANT", "text": "hello"},
        {"role": "OTHER", "text": "[System] approved"},
        {"role": "USER", "text": "thanks"},
    ]
    messages = as_messages(turns)
    assert [m["role"] for m in messages] == ["user", "assistant", "user"]
    assert messages[2]["content"] == [{"text": "[System] approved"}, {"text": "thanks"}]


class FakeMemoryClient:
    def __init__(self, events):
        self.events = events

    def list_events(self, **params):
        if params.get("nextToken"):
            return {"events": self.events[1:]}
        return {"events": self.events[:1], "nextToken": "more"}


def test_history_pages_sorts_and_keeps_the_latest_turns():
    start = datetime(2026, 10, 28, tzinfo=UTC)

    def event(seconds: int, role: str, text: str) -> dict:
        payload = [{"conversational": {"role": role, "content": {"text": text}}}]
        return {"eventTimestamp": start + timedelta(seconds=seconds), "payload": payload}

    client = FakeMemoryClient(
        [event(3, "USER", "c"), event(1, "USER", "a"), event(2, "ASSISTANT", "b")]
    )
    turns = ConversationMemory(client, "mem").history("C-1", "T-1", limit=2)
    assert [t["text"] for t in turns] == ["b", "c"]


def request(kind: str, **extra) -> TurnRequest:
    ticket = {
        "ticket_id": "T-1",
        "display_id": "T-1001",
        "customer_id": "C-1",
        "customer_first_name": "Asha",
        "status": "AGENT_WORKING",
    }
    return TurnRequest.model_validate({"kind": kind, "ticket": ticket, **extra})


def test_input_turns_for_each_kind():
    assert request("customer_message", message={"text": "hi"}).input_turn() == ("hi", "USER")
    approval = {
        "approval_id": "A-1",
        "decision": "APPROVED",
        "action": "REFUND",
        "amount": 480,
        "decided_by": "Priya",
    }
    text, role = request("approval_decision", approval=approval).input_turn()
    assert role == "OTHER" and "approved approval A-1" in text and "$480.00" in text
    assert request("brief_request").input_turn()[1] == "OTHER"


def test_prompt_adds_brief_instructions_and_customer_facts():
    prompt = system_prompt(request("brief_request"), ["Prefers store credit"])
    assert "Do not change anything" in prompt
    assert "- Prefers store credit" in prompt
    assert "Do not change anything" not in system_prompt(request("customer_message"), [])
