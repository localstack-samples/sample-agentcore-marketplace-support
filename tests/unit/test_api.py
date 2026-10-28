import json
from decimal import Decimal

import pytest

from stacklift import events
from stacklift.api.console import ConsoleDesk
from stacklift.api.customer import CustomerDesk
from stacklift.api.http import handle
from stacklift.rules import BusinessRules


class FakeQueue:
    def __init__(self):
        self.items: list[tuple[str, str, dict]] = []

    def enqueue(self, ticket_id: str, kind: str, ref: dict) -> None:
        self.items.append((ticket_id, str(kind), ref))


class FakeMemory:
    def __init__(self):
        self.turns: list[tuple[str, str]] = []

    def append(self, ticket: dict, text: str, role: str) -> None:
        self.turns.append((role, text))


class FakeNotifier:
    def __init__(self):
        self.sent: list[str] = []

    def publish(self, audience: str, ticket: dict, summary: str) -> str:
        self.sent.append(audience)
        return "m-1"


@pytest.fixture
def desk(world):
    queue, memory, notifier = FakeQueue(), FakeMemory(), FakeNotifier()
    routes = {
        **CustomerDesk(world.store, queue, memory, BusinessRules).routes(),
        **ConsoleDesk(world.store, queue, memory, notifier).routes(),
    }

    def call(route: str, who: str = "asha", body: dict | None = None, **params):
        claims = {
            "asha": {"cognito:groups": "[customers]", "custom:customer_id": "C-1"},
            "ben": {"cognito:groups": "[customers]", "custom:customer_id": "C-2"},
            "priya": {"cognito:groups": "[staff]", "name": "Priya"},
        }[who]
        event = {
            "routeKey": route,
            "pathParameters": params.get("path"),
            "queryStringParameters": params.get("query"),
            "body": json.dumps(body or {}),
            "requestContext": {"authorizer": {"jwt": {"claims": claims}}},
        }
        response = handle(routes, event)
        return response["statusCode"], json.loads(response["body"])

    call.queue, call.memory, call.notifier = queue, memory, notifier
    return call


def test_opening_a_ticket_queues_the_first_message(world, desk):
    world.order("O-1")
    status, ticket = desk("POST /tickets", body={"order_id": "O-1", "subject": "Late",
                                                 "message": "Where is it?"})
    assert status == 200
    assert (ticket["status"], ticket["display_id"]) == ("NEW", "T-1001")
    assert desk.queue.items == [(ticket["ticket_id"], "customer_message", {"event_seq": 1})]


def test_customers_cannot_see_other_customers_tickets_or_orders(world, desk):
    world.order("O-1")
    assert desk("POST /tickets", who="ben", body={"order_id": "O-1", "subject": "x",
                                                   "message": "y"})[0] == 404
    world.ticket()
    assert desk("GET /tickets/{id}", who="ben", path={"id": "T-1"})[0] == 404


def test_customer_events_hide_the_trace(world, desk):
    world.ticket()
    world.store.events.append("T-1", [events.message("customer", "hi"),
                                      events.staff_event("tool.call", {"tool": "get_order"})])
    status, visible = desk("GET /tickets/{id}/events", path={"id": "T-1"}, query={"after": "0"})
    assert [e["type"] for e in visible] == ["message"]


def test_replies_go_to_staff_while_they_own_the_ticket(world, desk):
    world.ticket(status="HUMAN_HANDLING")
    status, result = desk("POST /tickets/{id}/messages", path={"id": "T-1"}, body={"message": "ok"})
    assert result["routed_to"] == "staff"
    assert desk.queue.items == []
    assert desk.memory.turns == [("USER", "ok")]


def test_talk_to_a_human_escalates_and_asks_for_a_brief(world, desk):
    world.ticket(status="AWAITING_CUSTOMER")
    status, ticket = desk("POST /tickets/{id}/human", path={"id": "T-1"})
    assert ticket["status"] == "ESCALATED"
    assert desk.queue.items[0][1] == "brief_request"


def test_talk_to_a_human_during_a_turn_waits_for_the_turn(world, desk):
    world.ticket(status="AGENT_WORKING")
    desk("POST /tickets/{id}/human", path={"id": "T-1"})
    assert world.store.tickets.get("T-1")["human_requested"] is True


def test_rating_needs_a_resolved_ticket(world, desk):
    world.ticket(status="AWAITING_CUSTOMER")
    assert desk("POST /tickets/{id}/csat", path={"id": "T-1"}, body={"score": "up"})[0] == 409


def test_console_is_for_staff_only(desk):
    assert desk("GET /console/queue", who="asha")[0] == 403


def test_staff_claim_reply_and_resolve(world, desk):
    world.ticket(status="ESCALATED", display_id="T-1001")
    desk("POST /console/tickets/{id}/claim", who="priya", path={"id": "T-1"})
    status, ticket = desk("POST /console/tickets/{id}/reply", who="priya", path={"id": "T-1"},
                          body={"message": "Refund sent.", "resolve": True})
    assert (ticket["status"], ticket["assignee"]) == ("RESOLVED", "Priya")
    assert desk.memory.turns == [("ASSISTANT", "[Human support · Priya] Refund sent.")]
    assert desk.notifier.sent == ["customer"]


def test_approval_decision_queues_the_agent(world, desk):
    world.ticket(status="PENDING_APPROVAL")
    approval = world.store.approvals.create("T-1", "O-1", "REFUND", Decimal("480"), "cracked")
    status, decided = desk("POST /console/approvals/{id}", who="priya",
                           path={"id": approval["approval_id"]}, body={"decision": "APPROVE"})
    assert decided["status"] == "APPROVED"
    assert desk.queue.items == [("T-1", "approval_decision", {"approval_id": approval["approval_id"]})]


def test_queue_views(world, desk):
    world.ticket("T-1", status="ESCALATED")
    world.ticket("T-2", status="HUMAN_HANDLING", assignee="Priya")
    assert len(desk("GET /console/queue", who="priya", query={"status": "OPEN"})[1]) == 2
    assert [t["ticket_id"] for t in desk("GET /console/queue", who="priya",
                                         query={"status": "MINE"})[1]] == ["T-2"]
