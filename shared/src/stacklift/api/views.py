"""What each audience may see of a ticket."""

from typing import Any

from stacklift.jsonutil import plain
from stacklift.tools.context import order_total

CUSTOMER_FIELDS = (
    "ticket_id",
    "display_id",
    "subject",
    "status",
    "order_id",
    "created_at",
    "updated_at",
    "csat",
    "linked_ticket_id",
    "reopened_count",
)
QUEUE_FIELDS = (
    "ticket_id",
    "display_id",
    "subject",
    "status",
    "category",
    "sentiment",
    "assignee",
    "created_at",
    "updated_at",
    "customer_id",
    "order_id",
)


def customer_ticket(ticket: dict[str, Any]) -> dict[str, Any]:
    return plain({name: ticket[name] for name in CUSTOMER_FIELDS if name in ticket})


def queue_item(ticket: dict[str, Any]) -> dict[str, Any]:
    return plain({name: ticket[name] for name in QUEUE_FIELDS if name in ticket})


def staff_ticket(ticket: dict[str, Any]) -> dict[str, Any]:
    return plain({key: value for key, value in ticket.items() if key != "event_seq"})


def order_summary(order: dict[str, Any], seller: dict[str, Any]) -> dict[str, Any]:
    return plain(
        {
            "order_id": order["order_id"],
            "status": order["status"],
            "placed_at": order["placed_at"],
            "delivered_at": order.get("delivered_at", ""),
            "seller": seller["name"],
            "fulfillment": seller["fulfillment"],
            "items": [
                {"title": item["title"], "qty": item["qty"], "price": item["price"]}
                for item in order["items"]
            ],
            "total": order_total(order),
        }
    )


def event_view(event: dict[str, Any]) -> dict[str, Any]:
    return plain({key: value for key, value in event.items() if key != "ticket_id"})
