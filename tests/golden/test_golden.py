import time

import pytest
from api_client import Persona
from conversation import Conversation
from expectations import Observed, failures
from seed import reset_orders

import stack
from conftest import selected_cases

pytestmark = pytest.mark.golden


@pytest.mark.parity_gap("P1")
@pytest.mark.flaky(reruns=1)
@pytest.mark.parametrize("case", selected_cases(), ids=lambda case: case["id"])
def test_golden_ticket(case, target, staff, report):
    reset_orders(target, {case["order_id"]} if case.get("order_id") else set())
    started = time.monotonic()
    conversation = Conversation(case, Persona(target, case["persona"]), staff)
    try:
        ticket = conversation.play()
    except Exception as error:
        report.append(
            {
                "id": case["id"],
                "ticket_id": conversation.ticket_id,
                "passed": False,
                "problems": [repr(error)],
                "seconds": round(time.monotonic() - started, 1),
            }
        )
        raise
    seen = Observed(
        ticket=ticket,
        events=staff.events(conversation.ticket_id),
        transactions=stack.store(target).ledger.for_ticket(conversation.ticket_id),
        store=stack.store(target),
    )
    problems = failures(case["expect"], seen)
    report.append(_row(case, seen, problems, time.monotonic() - started))
    assert not problems, f"{case['id']} ({conversation.ticket_id}): {problems}"


def _row(case: dict, seen: Observed, problems: list[str], seconds: float) -> dict:
    usage = [e["payload"] for e in seen.events if e["type"] == "usage"]
    return {
        "id": case["id"],
        "ticket_id": seen.ticket["ticket_id"],
        "outcome": seen.ticket["status"],
        "passed": not problems,
        "problems": problems,
        "tools": sorted(t for t in seen.tools_called if t),
        "codes": sorted(c for c in seen.guardrail_codes if c),
        "input_tokens": sum(int(u.get("input_tokens", 0)) for u in usage),
        "output_tokens": sum(int(u.get("output_tokens", 0)) for u in usage),
        "model_id": usage[0].get("model_id") if usage else "",
        "seconds": round(seconds, 1),
    }
