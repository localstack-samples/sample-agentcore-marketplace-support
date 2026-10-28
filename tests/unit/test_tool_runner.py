from stacklift.rules import BusinessRules
from stacklift.tools.catalog import TOOLS
from stacklift.tools.context import ToolContext, bind_ticket
from stacklift.tools.runner import ToolRunner


def runner_for(world) -> ToolRunner:
    def context_for(ticket_id: str, read_only: bool) -> ToolContext:
        ticket, customer = bind_ticket(world.store, ticket_id, read_only)
        return ToolContext(
            world.store,
            BusinessRules(),
            world.context(ticket).now,
            ticket,
            customer,
            world.context(ticket).save_label,
        )

    return ToolRunner(TOOLS, context_for)


def test_strips_the_gateway_target_prefix(world):
    world.order("O-1")
    world.ticket()
    result = runner_for(world).run("orders___get_order", {"ticket_id": "T-1", "order_id": "O-1"})
    assert result["status"] == "OK"


def test_unknown_tools_and_tickets_return_envelopes(world):
    runner = runner_for(world)
    assert runner.run("orders___drop_tables", {"ticket_id": "T-1"})["code"] == "UNKNOWN_TOOL"
    assert runner.run("orders___get_order", {"ticket_id": "nope"})["status"] == "NOT_FOUND"


def test_mutating_tools_refuse_tickets_that_staff_own(world):
    world.order("O-1", status="PLACED")
    world.ticket(status="ESCALATED")
    result = runner_for(world).run(
        "orders___cancel_order", {"ticket_id": "T-1", "order_id": "O-1", "reason": "x"}
    )
    assert (result["status"], result["code"]) == ("NOT_ALLOWED", "TICKET_NOT_ACTIVE")


def test_read_only_tools_work_while_staff_own_the_ticket(world):
    world.order("O-1")
    world.ticket(status="ESCALATED")
    result = runner_for(world).run("orders___get_order", {"ticket_id": "T-1", "order_id": "O-1"})
    assert result["status"] == "OK"


def test_missing_arguments_become_invalid_input(world):
    world.ticket()
    result = runner_for(world).run("returns___issue_refund", {"ticket_id": "T-1"})
    assert (result["status"], result["code"]) == ("NOT_ALLOWED", "INVALID_INPUT")
