from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RiskLimits:
    max_position_qty: float = 0.01
    max_order_notional: float = 100.0
    max_unhedged_notional: float = 100.0
    max_unhedged_age_ms: int = 2_000
    max_hedge_slippage_bps: float = 30.0
    max_hedge_timeout_ms: int = 2_000
    max_outstanding_orders: int = 2
    max_unknown_commands: int = 0
    daily_loss_bps: float = 100.0

