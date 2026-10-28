"""API Gateway HTTP API (payload v2) requests and responses."""

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from stacklift.jsonutil import dumps
from stacklift.store import RecordNotFound, StaleWrite

logger = logging.getLogger(__name__)


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Request:
    route: str
    path: dict[str, str]
    query: dict[str, str]
    body: dict[str, Any]
    claims: dict[str, Any]

    @property
    def groups(self) -> set[str]:
        raw = self.claims.get("cognito:groups", "")
        names = raw if isinstance(raw, list) else str(raw).strip("[]").replace(",", " ").split()
        return set(names)

    @property
    def customer_id(self) -> str:
        customer_id = self.claims.get("custom:customer_id", "")
        if "customers" not in self.groups or not customer_id:
            raise ApiError(403, "This endpoint is for customers.")
        return customer_id

    @property
    def staff_name(self) -> str:
        self.require_group("staff")
        return self.claims.get("name") or self.claims.get("cognito:username", "staff")

    def require_group(self, group: str) -> None:
        if group not in self.groups:
            raise ApiError(403, f"This endpoint is for the {group} group.")

    def text(self, name: str, max_length: int = 4000) -> str:
        value = str(self.body.get(name, "")).strip()
        if not value:
            raise ApiError(400, f"'{name}' is required.")
        return value[:max_length]


Route = Callable[[Request], Any]


def handle(routes: dict[str, Route], event: dict[str, Any]) -> dict[str, Any]:
    try:
        request = parse(event)
        route = routes.get(request.route)
        if route is None:
            raise ApiError(404, f"No route {request.route}.")
        return respond(200, route(request))
    except ApiError as error:
        return respond(error.status, {"message": str(error)})
    except RecordNotFound:
        return respond(404, {"message": "Not found."})
    except StaleWrite:
        return respond(409, {"message": "The ticket changed. Reload and try again."})
    except Exception:
        logger.exception("request failed")
        return respond(500, {"message": "Something went wrong."})


def parse(event: dict[str, Any]) -> Request:
    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        raise ApiError(400, "The body must be JSON.") from None
    authorizer = event.get("requestContext", {}).get("authorizer", {})
    return Request(
        route=event.get("routeKey", ""),
        path=event.get("pathParameters") or {},
        query=event.get("queryStringParameters") or {},
        body=body if isinstance(body, dict) else {},
        claims=authorizer.get("jwt", {}).get("claims", {}),
    )


def respond(status: int, body: Any) -> dict[str, Any]:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json"},
        "body": dumps(body),
    }
