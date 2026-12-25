from __future__ import annotations

from perp_alpha.domain.models import FillReceipt


class MarkoutEngine:
    """Positive adverse markout always means bad for the maker."""

    @staticmethod
    def adverse_markout_bps(fill: FillReceipt, future_fair: float | None) -> float | None:
        if future_fair is None or fill.price <= 0:
            return None
        if fill.side.lower() == "buy":
            return (fill.price - future_fair) / fill.price * 10_000
        if fill.side.lower() == "sell":
            return (future_fair - fill.price) / fill.price * 10_000
        raise ValueError(f"unsupported fill side: {fill.side}")

