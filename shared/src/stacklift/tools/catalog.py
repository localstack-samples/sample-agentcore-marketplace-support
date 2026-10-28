"""The Gateway tool catalogue: Gateway target, handler and whether the tool changes data."""

from collections.abc import Callable
from dataclasses import dataclass

from stacklift.envelope import ToolResult
from stacklift.tools import claims, orders, returns, support
from stacklift.tools.args import ToolArgs
from stacklift.tools.context import ToolContext

Handler = Callable[[ToolContext, ToolArgs], ToolResult]

# The Gateway prefixes each tool name with its target and three underscores.
TARGET_SEPARATOR = "___"


@dataclass(frozen=True)
class Tool:
    target: str
    handler: Handler
    read_only: bool


TOOLS: dict[str, Tool] = {
    "get_customer_orders": Tool("orders", orders.get_customer_orders, read_only=True),
    "get_order": Tool("orders", orders.get_order, read_only=True),
    "cancel_order": Tool("orders", orders.cancel_order, read_only=False),
    "update_shipping_address": Tool("orders", orders.update_shipping_address, read_only=False),
    "check_return_eligibility": Tool("returns", returns.check_return_eligibility, read_only=True),
    "create_return": Tool("returns", returns.create_return, read_only=False),
    "issue_refund": Tool("returns", returns.issue_refund, read_only=False),
    "check_guarantee_eligibility": Tool(
        "claims", claims.check_guarantee_eligibility, read_only=True
    ),
    "file_guarantee_claim": Tool("claims", claims.file_guarantee_claim, read_only=False),
    "get_support_context": Tool("support", support.get_support_context, read_only=True),
}

KNOWLEDGE_TOOL = "search_policies"


def short_name(gateway_tool_name: str) -> str:
    return gateway_tool_name.rsplit(TARGET_SEPARATOR, 1)[-1]
