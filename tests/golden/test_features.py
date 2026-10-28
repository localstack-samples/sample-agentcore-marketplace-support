"""Golden checks for the optional features. Each one runs only when its flag is on."""

import time

import pytest
import yaml
from api_client import Persona
from conversation import Conversation
from expectations import Observed, failures
from seed import reset_orders

import stack
from conftest import GOLDEN

pytestmark = pytest.mark.golden
EXTRACTION_TIMEOUT_SECONDS = 300


def feature_on(target: str, name: str) -> bool:
    return bool(stack.outputs(target).get("features", {}).get(name))


def golden_case(case_id: str) -> dict:
    return next(case for case in yaml.safe_load(GOLDEN.read_text()) if case["id"] == case_id)


def play(target: str, staff, case: dict) -> Observed:
    reset_orders(target, {case["order_id"]} if case.get("order_id") else set())
    conversation = Conversation(case, Persona(target, case["persona"]), staff)
    ticket = conversation.play()
    return Observed(
        ticket=ticket,
        events=staff.events(conversation.ticket_id),
        transactions=stack.store(target).ledger.for_ticket(conversation.ticket_id),
        store=stack.store(target),
    )


@pytest.mark.parity_gap("P1")
@pytest.mark.parity_gap("P3")
@pytest.mark.parametrize("case_id", ["GT-06", "GT-08"])
def test_returns_go_through_the_specialist(target, staff, case_id):
    if not feature_on(target, "specialist_agent"):
        pytest.skip("specialist agent is off")
    case = golden_case(case_id)
    seen = play(target, staff, case)
    expect = {**case["expect"], "tools_called": ["ask_returns_specialist"]}
    assert not failures(expect, seen), failures(expect, seen)


@pytest.mark.parity_gap("P1")
@pytest.mark.parity_gap("P4")
def test_escalation_stops_the_agent_session(target, staff):
    if not feature_on(target, "stop_session"):
        pytest.skip("stop session is off")
    seen = play(target, staff, golden_case("GT-17"))
    assert seen.ticket["status"] == "ESCALATED"
    assert any(e["type"] == "session.stopped" for e in seen.events)


@pytest.mark.parity_gap("P1")
@pytest.mark.parity_gap("P5")
def test_long_term_memory_carries_preferences_to_the_next_ticket(target, staff):
    if not feature_on(target, "long_term_memory"):
        pytest.skip("long-term memory is off")
    first = {
        "persona": "dana@example.com",
        "order_id": "O-1032",
        "subject": "Refund preference",
        "message": "Please remember for the future: I always want refunds as StackLift store "
        "credit, never back to my card. Has my cookbook from order O-1032 arrived?",
        "expect": {},
    }
    play(target, staff, first)
    wait_for_records(target, "C-1004")
    second = {
        **first,
        "order_id": "O-1030",
        "subject": "Espresso machine",
        "message": "Hi, what is the status of my espresso machine order O-1030?",
    }
    seen = play(target, staff, second)
    started = [e for e in seen.events if e["type"] == "turn.started"]
    assert int(started[0]["payload"].get("customer_facts_loaded", 0)) >= 1


def wait_for_records(target: str, customer_id: str) -> None:
    outputs = stack.outputs(target)
    memory = stack.client(target, "bedrock-agentcore")
    deadline = time.monotonic() + EXTRACTION_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        records = memory.list_memory_records(
            memoryId=outputs["memory_id"], namespace=f"/customers/{customer_id}/preferences"
        ).get("memoryRecordSummaries", [])
        if records:
            return
        time.sleep(15)
    pytest.fail("no long-term memory records were extracted in time")
