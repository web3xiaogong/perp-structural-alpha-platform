from __future__ import annotations

from dataclasses import dataclass

from perp_alpha.domain.models import FillReceipt, HedgeReceipt, RewardEstimate


@dataclass(frozen=True)
class PnLAttribution:
    maker_spread_capture_bps: float
    maker_rebate_bps: float
    hedge_cost_bps: float
    hedge_fee_bps: float
    local_fee_bps: float
    adverse_markout_bps: float
    residual_loss_bps: float
    ev_without_reward_bps: float
    ev_with_reward_bps: float


class PnLAttributor:
    def attribute(
        self,
        maker_fill: FillReceipt,
        hedge_receipts: list[HedgeReceipt],
        markout_bps: float,
        maker_rebate_bps: float = 0.0,
        residual_loss_bps: float = 0.0,
        reward: RewardEstimate | None = None,
    ) -> PnLAttribution:
        filled = sum(receipt.filled_qty for receipt in hedge_receipts)
        if maker_fill.quantity <= 0:
            raise ValueError("maker fill quantity must be positive")
        hedge_notional = sum((receipt.avg_price or 0.0) * receipt.filled_qty for receipt in hedge_receipts)
        hedge_avg = hedge_notional / filled if filled else None
        if hedge_avg is None:
            spread = 0.0
        elif maker_fill.side.lower() == "buy":
            spread = (hedge_avg - maker_fill.price) / maker_fill.price * 10_000
        else:
            spread = (maker_fill.price - hedge_avg) / maker_fill.price * 10_000
        hedge_fee_bps = sum((receipt.fee or 0.0) for receipt in hedge_receipts) / (maker_fill.price * maker_fill.quantity) * 10_000
        local_fee_bps = (maker_fill.fee or 0.0) / (maker_fill.price * maker_fill.quantity) * 10_000
        base = spread + maker_rebate_bps - hedge_fee_bps - local_fee_bps - markout_bps - residual_loss_bps
        reward_bps = 0.0 if reward is None else (reward.estimated_reward_bps.get("base") or 0.0)
        return PnLAttribution(spread, maker_rebate_bps, max(0.0, -spread), hedge_fee_bps, local_fee_bps, markout_bps, residual_loss_bps, base, base + reward_bps)

