import pytest

from stacklift import events
from stacklift.turns import TurnFailed, TurnRunner

BRIEF = {"summary": "needs review", "category": "refund", "sentiment": "neutral"}


class FakeNotifier:
    def __init__(self):
        self.sent: list[tuple[str, str]] = []

    def publish(self, audience: str, ticket: dict, summary: str) -> str:
        self.sent.append((audience, ticket["status"]))
        return f"msg-{len(self.sent)}"


class ScriptedAgent:
    def __init__(self, traces: list[dict]):
        self.traces = traces
        self.calls: list[tuple[str, dict]] = []
        self.stopped: list[str] = []

    def stream_turn(self, session_id: str, payload: dict):
        self.calls.append((session_id, payload))
        yield from self.traces

    def stop_session(self, ticket_id: str) -> None:
        self.stopped.append(ticket_id)


def finished(outcome: str, **extra) -> dict:
    return {"type": "turn.finished", "outcome": outcome, "customer_message": "Hi Asha", **extra}


@pytest.fixture
def ticket(world):
    ticket = world.ticket(display_id="T-1001", status="NEW")
    world.store.events.append("T-1", [events.message("customer", "Where is my order?")])
    return ticket


def run(world, traces, work=None, final_attempt=False):
    agent, notifier = ScriptedAgent(traces), FakeNotifier()
    work = work or {"ticket_id": "T-1", "kind": "customer_message", "ref": {"event_seq": 1}}
    TurnRunner(world.store, agent, notifier).handle(work, final_attempt)
    return agent, notifier


def event_types(world) -> list[str]:
    return [e["type"] for e in world.store.events.list_after("T-1", 0)]


def test_resolved_turn_updates_the_ticket_and_tells_the_customer(world, ticket):
    agent, notifier = run(world, [{"type": "turn.started"}, finished("RESOLVED")])
    assert agent.calls[0][0] == "ticket-T-1"
    assert agent.calls[0][1]["message"] == {"text": "Where is my order?"}
    assert agent.calls[0][1]["ticket"]["customer_first_name"] == "Asha"
    assert world.store.tickets.get("T-1")["status"] == "RESOLVED"
    assert notifier.sent == [("customer", "RESOLVED")]
    assert {"turn.started", "message", "notification.sent"} <= set(event_types(world))


def test_claimed_resolution_after_an_approval_request_is_overridden(world, ticket):
    traces = [
        {
            "type": "tool.result",
            "tool": "issue_refund",
            "status": "REQUIRES_APPROVAL",
            "approval_id": "A-1",
        },
        finished("RESOLVED"),
    ]
    run(world, traces)
    stored = world.store.tickets.get("T-1")
    assert (stored["status"], stored["approval_id"]) == ("PENDING_APPROVAL", "A-1")
    assert "guardrail.override" in event_types(world)


def test_escalation_stores_the_brief_for_staff(world, ticket):
    agent, notifier = run(world, [finished("ESCALATED", brief=BRIEF)])
    assert agent.stopped == ["T-1"]
    assert "session.stopped" in event_types(world)
    stored = world.store.tickets.get("T-1")
    assert (stored["status"], stored["category"]) == ("ESCALATED", "refund")
    assert notifier.sent == [("team", "ESCALATED")]


def test_a_turn_without_finish_is_retried_and_finally_escalated(world, ticket):
    with pytest.raises(TurnFailed):
        run(world, [{"type": "error", "message": "model down"}])
    run(world, [{"type": "error", "message": "model down"}], final_attempt=True)
    stored = world.store.tickets.get("T-1")
    assert (stored["status"], stored["category"]) == ("ESCALATED", "agent_failure")


def test_work_for_a_ticket_staff_own_is_skipped(world):
    world.ticket(display_id="T-1001", status="HUMAN_HANDLING")
    agent, _ = run(world, [finished("RESOLVED")])
    assert agent.calls == []
    assert event_types(world) == ["work.skipped"]


def test_reply_to_a_resolved_ticket_reopens_it(world):
    world.ticket(display_id="T-1001", status="RESOLVED")
    world.store.events.append("T-1", [events.message("customer", "It broke again")])
    agent, _ = run(world, [finished("AWAITING_CUSTOMER")])
    assert agent.calls[0][1]["ticket"]["reopened"] is True
    stored = world.store.tickets.get("T-1")
    assert (stored["status"], stored["reopened_count"]) == ("AWAITING_CUSTOMER", 1)


def test_human_request_during_a_turn_wins_over_the_agent(world):
    world.ticket(display_id="T-1001", status="NEW", human_requested=True)
    world.store.events.append("T-1", [events.message("customer", "hello")])
    run(world, [finished("RESOLVED")])
    assert world.store.tickets.get("T-1")["status"] == "ESCALATED"


def test_the_approval_stays_on_the_ticket_after_the_approved_turn(world):
    world.ticket(display_id="T-1001", status="PENDING_APPROVAL", approval_id="A-1")
    world.store.approvals.create("T-1", "O-1", "REFUND", 480, "cracked")
    approval_id = world.store.approvals.list_by_status("PENDING")[0]["approval_id"]
    world.store.tickets.update("T-1", {"approval_id": approval_id})
    world.store.approvals.decide(approval_id, True, "Priya", "")
    work = {"ticket_id": "T-1", "kind": "approval_decision", "ref": {"approval_id": approval_id}}
    run(world, [finished("RESOLVED")], work=work)
    assert world.store.tickets.get("T-1")["approval_id"] == approval_id


def test_a_brief_request_escalates_a_ticket_whose_customer_asked_for_a_person(world):
    world.ticket(display_id="T-1001", status="AWAITING_CUSTOMER", human_requested=True)
    brief = {
        "type": "turn.finished",
        "outcome": "ESCALATED",
        "customer_message": "A person will reply.",
        "brief": BRIEF,
    }
    agent, _ = run(world, [brief], work={"ticket_id": "T-1", "kind": "brief_request", "ref": {}})
    stored = world.store.tickets.get("T-1")
    assert agent.calls and agent.calls[0][1]["kind"] == "brief_request"
    assert (stored["status"], stored["human_requested"]) == ("ESCALATED", False)
    assert stored["brief"]["summary"] == "needs review"


def test_runtime_errors_without_a_type_are_stored_as_errors():
    stored = events.from_agent(
        {"error": "Unable to locate credentials", "error_type": "NoCredentialsError"}
    )
    assert stored["type"] == "error"
    assert stored["payload"]["error_type"] == "NoCredentialsError"
