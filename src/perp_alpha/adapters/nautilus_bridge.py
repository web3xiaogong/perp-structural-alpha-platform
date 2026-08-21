from __future__ import annotations

from typing import Any, Protocol

from perp_alpha.domain.models import MarketSnapshot, OrderIntent


class NautilusBridge(Protocol):
    """Offline seam for a pinned Nautilus native adapter; no credentials here."""

    def market_snapshot(self, event: Any) -> MarketSnapshot: ...

    def submit(self, intent: OrderIntent) -> Any: ...

    def query(self, client_order_id: str) -> Any: ...

