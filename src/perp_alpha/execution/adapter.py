from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from perp_alpha.domain.enums import ExecutionStatus, Venue
from perp_alpha.domain.models import OrderIntent
from perp_alpha.domain.ids import new_id


@dataclass(frozen=True)
class VenueOrder:
    order_id: str
    client_order_id: str
    status: ExecutionStatus
    filled_qty: float = 0.0
    avg_price: float | None = None
    venue_trade_id: str | None = None
    reason: str | None = None


class ExecutionAdapter(Protocol):
    venue: Venue

    def submit(self, intent: OrderIntent) -> VenueOrder: ...

    def query(self, client_order_id: str) -> VenueOrder | None: ...


class InMemoryExecutionAdapter:
    """Offline fixture adapter. It cannot contact a venue by construction."""

    def __init__(self, venue: Venue, auto_fill: bool = False, unknown_submit: bool = False) -> None:
        self.venue = venue
        self.auto_fill = auto_fill
        self.unknown_submit = unknown_submit
        self.orders: dict[str, VenueOrder] = {}

    def submit(self, intent: OrderIntent) -> VenueOrder:
        if self.unknown_submit:
            order = VenueOrder(new_id("venue_order"), intent.client_order_id, ExecutionStatus.UNKNOWN, reason="fixture_timeout")
        elif self.auto_fill:
            order = VenueOrder(new_id("venue_order"), intent.client_order_id, ExecutionStatus.FILLED, intent.quantity, intent.limit_price, new_id("trade"))
        else:
            order = VenueOrder(new_id("venue_order"), intent.client_order_id, ExecutionStatus.ACKNOWLEDGED)
        self.orders[intent.client_order_id] = order
        return order

    def query(self, client_order_id: str) -> VenueOrder | None:
        return self.orders.get(client_order_id)

