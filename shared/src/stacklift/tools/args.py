from decimal import Decimal, InvalidOperation
from typing import Any

from stacklift.envelope import not_allowed
from stacklift.jsonutil import money


class ToolArgs:
    """Typed access to the arguments of one tool call. Bad input becomes INVALID_INPUT."""

    def __init__(self, values: dict[str, Any]):
        self._values = values

    def text(self, name: str) -> str:
        value = self._values.get(name)
        if not isinstance(value, str) or not value.strip():
            raise not_allowed("INVALID_INPUT", f"'{name}' is required and must be text.")
        return value.strip()

    def optional_text(self, name: str) -> str:
        value = self._values.get(name)
        return value.strip() if isinstance(value, str) else ""

    def amount(self, name: str) -> Decimal:
        try:
            value = money(self._values.get(name))
        except (InvalidOperation, TypeError, ValueError):
            raise not_allowed("INVALID_INPUT", f"'{name}' must be a number.") from None
        if value <= 0:
            raise not_allowed("INVALID_AMOUNT", f"'{name}' must be greater than zero.")
        return value

    def choice(self, name: str, allowed: tuple[str, ...]) -> str:
        value = self.text(name)
        if value not in allowed:
            raise not_allowed("INVALID_INPUT", f"'{name}' must be one of {', '.join(allowed)}.")
        return value

    def mapping(self, name: str) -> dict[str, Any]:
        value = self._values.get(name)
        if not isinstance(value, dict):
            raise not_allowed("INVALID_INPUT", f"'{name}' must be an object.")
        return value

    def integer(self, name: str, default: int) -> int:
        value = self._values.get(name, default)
        try:
            return int(value)
        except (TypeError, ValueError):
            raise not_allowed("INVALID_INPUT", f"'{name}' must be a whole number.") from None
