from stacklift.consistency import ToolObservation, reconcile
from stacklift.tickets import Outcome


def never_pending(_approval_id: str) -> bool:
    return False


def always_pending(_approval_id: str) -> bool:
    return True


def test_keeps_outcome_when_tools_agree():
    observed = [ToolObservation("issue_refund", "REFUNDED")]
    verdict = reconcile(Outcome.RESOLVED, "", observed, never_pending)
    assert verdict.outcome is Outcome.RESOLVED
    assert not verdict.overridden


def test_escalation_required_overrides_resolved():
    observed = [ToolObservation("issue_refund", "ESCALATE_REQUIRED", "ACCOUNT_FLAGGED")]
    verdict = reconcile(Outcome.RESOLVED, "", observed, never_pending)
    assert verdict.outcome is Outcome.ESCALATED
    assert "ACCOUNT_FLAGGED" in verdict.override_reason


def test_requires_approval_overrides_resolved_with_the_tool_approval_id():
    observed = [ToolObservation("issue_refund", "REQUIRES_APPROVAL", "AUTO_REFUND_LIMIT", "A-9")]
    verdict = reconcile(Outcome.RESOLVED, "", observed, never_pending)
    assert verdict.outcome is Outcome.PENDING_APPROVAL
    assert verdict.approval_id == "A-9"
    assert verdict.overridden


def test_pending_approval_with_the_right_id_is_kept():
    observed = [ToolObservation("issue_refund", "REQUIRES_APPROVAL", "AUTO_REFUND_LIMIT", "A-9")]
    verdict = reconcile(Outcome.PENDING_APPROVAL, "A-9", observed, never_pending)
    assert verdict.outcome is Outcome.PENDING_APPROVAL
    assert not verdict.overridden


def test_escalating_instead_of_waiting_for_approval_is_allowed():
    observed = [ToolObservation("issue_refund", "REQUIRES_APPROVAL", "AUTO_REFUND_LIMIT", "A-9")]
    assert reconcile(Outcome.ESCALATED, "", observed, never_pending).outcome is Outcome.ESCALATED


def test_pending_approval_without_an_approval_escalates():
    verdict = reconcile(Outcome.PENDING_APPROVAL, "made-up", [], never_pending)
    assert verdict.outcome is Outcome.ESCALATED
    assert verdict.overridden


def test_pending_approval_from_an_earlier_turn_is_kept():
    verdict = reconcile(Outcome.PENDING_APPROVAL, "A-1", [], always_pending)
    assert verdict.outcome is Outcome.PENDING_APPROVAL
    assert verdict.approval_id == "A-1"
