from __future__ import annotations

from dataclasses import dataclass

from perp_alpha.domain.enums import QuoteSide
from perp_alpha.domain.models import FairPrice, FeatureSnapshot, MarketSnapshot, QuoteDecision, RiskDecision, utc_now_ms


@dataclass(frozen=True)
class QuotePolicyConfig:
    minimum_edge_bps: float = 5.0
    quote_ttl_ms: int = 750
    policy_version: str = "quote-policy-v1"


class OneSidedMakerPolicy:
    def __init__(self, config: QuotePolicyConfig = QuotePolicyConfig()) -> None:
        self.config = config

    def decide(
        self,
        fair: FairPrice,
        local: MarketSnapshot,
        risk: RiskDecision,
        features: FeatureSnapshot | None = None,
        now_ms: int | None = None,
    ) -> QuoteDecision:
        now = now_ms if now_ms is not None else utc_now_ms()
        if not risk.approved:
            return QuoteDecision(QuoteSide.NONE, None, 0.0, self.config.quote_ttl_ms, (f"RISK_{risk.reason_code}",), fair.version, None, now)
        if not fair.trusted or fair.price is None:
            return QuoteDecision(QuoteSide.NONE, None, 0.0, self.config.quote_ttl_ms, ("UNTRUSTED_FAIR", fair.reason or "fair_gate"), fair.version, None, now)
        if not local.usable_bbo or local.mid is None:
            return QuoteDecision(QuoteSide.NONE, None, 0.0, self.config.quote_ttl_ms, ("LOCAL_BBO_UNAVAILABLE",), fair.version, None, now)
        deviation = (fair.price - local.mid) / local.mid * 10_000
        if deviation >= self.config.minimum_edge_bps:
            return QuoteDecision(QuoteSide.BID_ONLY, local.bid, risk.max_qty, self.config.quote_ttl_ms, ("FAIR_ABOVE_LOCAL",), fair.version, deviation, now)
        if deviation <= -self.config.minimum_edge_bps:
            return QuoteDecision(QuoteSide.ASK_ONLY, local.ask, risk.max_qty, self.config.quote_ttl_ms, ("FAIR_BELOW_LOCAL",), fair.version, -deviation, now)
        return QuoteDecision(QuoteSide.NONE, None, 0.0, self.config.quote_ttl_ms, ("EDGE_BELOW_THRESHOLD",), fair.version, deviation, now)

