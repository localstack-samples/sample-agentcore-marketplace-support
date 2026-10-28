"""The invoker's check that the agent's proposed outcome matches what the tools said.

The agent only proposes an outcome. Tool results are binding, so a mismatch is
overridden here and recorded as a guardrail.override event.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from stacklift.tickets import Outcome


@dataclass(frozen=True)
class ToolObservation:
    tool: str
    status: str
    code: str = ""
    approval_id: str = ""


@dataclass(frozen=True)
class Verdict:
    outcome: Outcome
    approval_id: str = ""
    override_reason: str = ""

    @property
    def overridden(self) -> bool:
        return bool(self.override_reason)


def reconcile(
    proposed: Outcome,
    proposed_approval_id: str,
    observations: Iterable[ToolObservation],
    is_pending_approval: Callable[[str], bool],
) -> Verdict:
    observed = list(observations)
    if any(o.status == "ESCALATE_REQUIRED" for o in observed):
        return _escalation_required(proposed, observed)
    approvals = [o.approval_id for o in observed if o.status == "REQUIRES_APPROVAL"]
    if approvals:
        return _approval_required(proposed, proposed_approval_id, approvals[-1])
    if proposed is Outcome.PENDING_APPROVAL and not is_pending_approval(proposed_approval_id):
        return Verdict(Outcome.ESCALATED, override_reason="no pending approval matches the claim")
    return Verdict(proposed, proposed_approval_id)


def _escalation_required(proposed: Outcome, observed: list[ToolObservation]) -> Verdict:
    if proposed is Outcome.ESCALATED:
        return Verdict(proposed)
    codes = ", ".join(o.code for o in observed if o.status == "ESCALATE_REQUIRED")
    return Verdict(Outcome.ESCALATED, override_reason=f"tool required escalation ({codes})")


def _approval_required(proposed: Outcome, proposed_id: str, required_id: str) -> Verdict:
    if proposed is Outcome.ESCALATED:
        return Verdict(proposed)
    if proposed is Outcome.PENDING_APPROVAL and proposed_id == required_id:
        return Verdict(proposed, required_id)
    return Verdict(
        Outcome.PENDING_APPROVAL,
        required_id,
        override_reason=f"tool required approval {required_id}",
    )
