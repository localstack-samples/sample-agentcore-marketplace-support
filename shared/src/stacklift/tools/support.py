"""Customer context for the agent, including the repeat-contact guardrail."""

from datetime import timedelta

from stacklift.clock import to_iso
from stacklift.envelope import ToolResult, escalate, ok
from stacklift.tools.args import ToolArgs
from stacklift.tools.context import ToolContext


def get_support_context(ctx: ToolContext, _args: ToolArgs) -> ToolResult:
    contacts = _contacts_about_order(ctx)
    if contacts >= ctx.rules.repeat_contact_threshold:
        raise escalate(
            "REPEAT_CONTACT",
            f"This is contact {contacts} about this order in "
            f"{ctx.rules.repeat_contact_window_days} days. Staff must take over.",
        )
    return ok(
        {
            "customer_first_name": ctx.customer["name"].split()[0],
            "tier": ctx.customer.get("tier", "standard"),
            "member_since": ctx.customer.get("created_at", ""),
            "ticket_order_id": ctx.ticket.get("order_id", ""),
            "contacts_about_order": contacts,
        },
        "Customer context loaded.",
    )


def _contacts_about_order(ctx: ToolContext) -> int:
    order_id = ctx.ticket.get("order_id")
    if not order_id:
        return 1
    since = to_iso(ctx.now - timedelta(days=ctx.rules.repeat_contact_window_days))
    return len(ctx.store.tickets.list_for_order_since(order_id, since))
