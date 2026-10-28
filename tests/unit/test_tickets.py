import pytest

from stacklift.tickets import accepts_work, is_reopen, moves_to_agent_working


@pytest.mark.parametrize(
    ("status", "kind", "accepted"),
    [
        ("NEW", "customer_message", True),
        ("AWAITING_CUSTOMER", "customer_message", True),
        ("RESOLVED", "customer_message", True),
        ("ESCALATED", "customer_message", False),
        ("HUMAN_HANDLING", "customer_message", False),
        ("PENDING_APPROVAL", "customer_message", False),
        ("PENDING_APPROVAL", "approval_decision", True),
        ("RESOLVED", "approval_decision", False),
        ("ESCALATED", "brief_request", True),
        ("NEW", "brief_request", False),
        ("AGENT_WORKING", "customer_message", True),
    ],
)
def test_work_is_accepted_only_from_the_allowed_statuses(status, kind, accepted):
    assert accepts_work(status, kind) is accepted


def test_reopen_and_agent_ownership():
    assert is_reopen("CLOSED") and not is_reopen("AWAITING_CUSTOMER")
    assert moves_to_agent_working("customer_message")
    assert not moves_to_agent_working("brief_request")
