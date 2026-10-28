"""Atomic counters for the ops dashboard, one item per day and metric."""

from datetime import timedelta
from decimal import Decimal
from typing import Any

from boto3.dynamodb.conditions import Key

from stacklift.clock import utc_now
from stacklift.store.base import query_all

COUNTER_DAY = "all"


class MetricsRepo:
    def __init__(self, table):
        self._table = table

    def increment(self, metric: str, by: int | Decimal = 1) -> None:
        if by:
            self._add(utc_now().strftime("%Y-%m-%d"), metric, by)

    def next_number(self, name: str) -> int:
        return int(self._add(COUNTER_DAY, name, 1))

    def last_days(self, days: int) -> dict[str, dict[str, Any]]:
        today = utc_now().date()
        result = {}
        for offset in range(days):
            day = (today - timedelta(days=offset)).isoformat()
            items = query_all(self._table, KeyConditionExpression=Key("day").eq(day))
            result[day] = {item["metric"]: item["value"] for item in items}
        return result

    def _add(self, day: str, metric: str, by: int | Decimal) -> int | Decimal:
        result = self._table.update_item(
            Key={"day": day, "metric": metric},
            UpdateExpression="ADD #value :by",
            ExpressionAttributeNames={"#value": "value"},
            ExpressionAttributeValues={":by": by},
            ReturnValues="UPDATED_NEW",
        )
        return result["Attributes"]["value"]
