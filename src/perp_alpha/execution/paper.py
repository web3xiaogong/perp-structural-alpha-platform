from __future__ import annotations

from perp_alpha.domain.enums import ExecutionStatus, Venue
from perp_alpha.domain.ids import new_id
from perp_alpha.domain.models import OrderIntent
from .adapter import ExecutionAdapter, VenueOrder


class PaperExecutionAdapter:
    """Deterministic paper adapter; it never opens a network connection."""

    def __init__(self, venue: Venue, fill_ratio: float = 1.0, slippage_bps: float = 0.0) -> None:
        if not 0 < fill_ratio <= 1:
            raise ValueError("paper fill_ratio must be in (0, 1]")
        if slippage_bps < 0:
            raise ValueError("paper slippage_bps must be non-negative")
        self.venue = venue
        self.fill_ratio = fill_ratio
        self.slippage_bps = slippage_bps
        self.orders: dict[str, VenueOrder] = {}

    def submit(self, intent: OrderIntent) -> VenueOrder:
        if intent.quantity <= 0:
            order = VenueOrder(new_id("paper_order"), intent.client_order_id, ExecutionStatus.REJECTED, reason="non_positive_quantity")
        else:
            filled = intent.quantity * self.fill_ratio
            base = intent.limit_price or 0.0
            direction = 1.0 if intent.side.lower() == "buy" else -1.0
            price = base * (1.0 + direction * self.slippage_bps / 10_000) if base > 0 else None
            status = ExecutionStatus.FILLED if self.fill_ratio == 1.0 else ExecutionStatus.PARTIAL
            order = VenueOrder(new_id("paper_order"), intent.client_order_id, status, filled, price, new_id("paper_trade"))
        self.orders[intent.client_order_id] = order
        return order

    def query(self, client_order_id: str) -> VenueOrder | None:
        return self.orders.get(client_order_id)


class TestnetExecutionAdapter:
    """Safety wrapper for an injected pinned Nautilus execution adapter."""

    def __init__(self, delegate: ExecutionAdapter, enabled: bool = False) -> None:
        self.delegate = delegate
        self.enabled = enabled
        self.venue = delegate.venue

    def submit(self, intent: OrderIntent) -> VenueOrder:
        if not self.enabled:
            raise PermissionError("testnet execution is disabled")
        return self.delegate.submit(intent)

    def query(self, client_order_id: str) -> VenueOrder | None:
        if not self.enabled:
            raise PermissionError("testnet execution is disabled")
        return self.delegate.query(client_order_id)
