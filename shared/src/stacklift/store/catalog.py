"""Seeded marketplace data: customers, sellers, orders and seller cases."""

from typing import Any

from stacklift.store.base import conditional, get_item, query_index, set_expression


class CustomerRepo:
    def __init__(self, table):
        self._table = table

    def get(self, customer_id: str) -> dict[str, Any]:
        return get_item(self._table, {"customer_id": customer_id})

    def put(self, customer: dict[str, Any]) -> None:
        self._table.put_item(Item=customer)


class SellerRepo:
    def __init__(self, table):
        self._table = table

    def get(self, seller_id: str) -> dict[str, Any]:
        return get_item(self._table, {"seller_id": seller_id})

    def put(self, seller: dict[str, Any]) -> None:
        self._table.put_item(Item=seller)


class OrderRepo:
    def __init__(self, table):
        self._table = table

    def get(self, order_id: str) -> dict[str, Any]:
        return get_item(self._table, {"order_id": order_id})

    def put(self, order: dict[str, Any]) -> None:
        self._table.put_item(Item=order)

    def list_for_customer(self, customer_id: str) -> list[dict[str, Any]]:
        return query_index(
            self._table, "by_customer", "customer_id", customer_id, ScanIndexForward=False
        )

    def update_if_status(self, order_id: str, allowed: set[str], changes: dict[str, Any]) -> None:
        expression, names, values = set_expression(changes)
        names["#status_guard"] = "status"
        values.update({f":allowed{i}": status for i, status in enumerate(sorted(allowed))})
        allowed_list = ", ".join(f":allowed{i}" for i in range(len(allowed)))
        conditional(
            self._table.update_item,
            Key={"order_id": order_id},
            UpdateExpression=expression,
            ConditionExpression=f"#status_guard IN ({allowed_list})",
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
        )


class SellerCaseRepo:
    def __init__(self, table):
        self._table = table

    def put(self, case: dict[str, Any]) -> None:
        self._table.put_item(Item=case)

    def for_order(self, order_id: str) -> list[dict[str, Any]]:
        return query_index(self._table, "by_order", "order_id", order_id)
