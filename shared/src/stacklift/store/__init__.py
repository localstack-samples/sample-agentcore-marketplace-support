"""DynamoDB repositories. One class per table, grouped behind a Store."""

from dataclasses import dataclass

from stacklift.store.base import RecordNotFound, StaleWrite
from stacklift.store.catalog import CustomerRepo, OrderRepo, SellerCaseRepo, SellerRepo
from stacklift.store.metrics import MetricsRepo
from stacklift.store.money import ApprovalRepo, LedgerRepo
from stacklift.store.tickets import EventRepo, TicketRepo

TABLE_NAMES = (
    "customers",
    "sellers",
    "orders",
    "seller_cases",
    "tickets",
    "ticket_events",
    "approvals",
    "transactions",
    "metrics",
)

__all__ = ["RecordNotFound", "StaleWrite", "Store", "TABLE_NAMES", "open_store"]


@dataclass(frozen=True)
class Store:
    customers: CustomerRepo
    sellers: SellerRepo
    orders: OrderRepo
    seller_cases: SellerCaseRepo
    tickets: TicketRepo
    events: EventRepo
    approvals: ApprovalRepo
    ledger: LedgerRepo
    metrics: MetricsRepo


def open_store(dynamodb, table_prefix: str) -> Store:
    def table(name: str):
        return dynamodb.Table(f"{table_prefix}{name}")

    tickets = TicketRepo(table("tickets"))
    metrics = MetricsRepo(table("metrics"))
    return Store(
        customers=CustomerRepo(table("customers")),
        sellers=SellerRepo(table("sellers")),
        orders=OrderRepo(table("orders")),
        seller_cases=SellerCaseRepo(table("seller_cases")),
        tickets=tickets,
        events=EventRepo(table("ticket_events"), tickets),
        approvals=ApprovalRepo(table("approvals")),
        ledger=LedgerRepo(table("transactions")),
        metrics=metrics,
    )
