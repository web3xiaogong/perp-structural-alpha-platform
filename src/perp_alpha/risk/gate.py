from __future__ import annotations


from perp_alpha.domain.enums import CircuitScope
from perp_alpha.domain.models import FairPrice, MarketSnapshot, RiskDecision, SourceHealth, UnhedgedExposure
from perp_alpha.domain.ids import new_id
from .circuit_breaker import CircuitBreaker
from .limits import RiskLimits


class RiskGate:
    def __init__(
        self,
        limits: RiskLimits = RiskLimits(),
        breaker: CircuitBreaker | None = None,
        config_version: str = "risk-v1",
    ) -> None:
        self.limits = limits
        self.breaker = breaker or CircuitBreaker()
        self.config_version = config_version
        self._unknown_commands = 0
        self._outstanding_orders = 0

    def set_outstanding_orders(self, count: int) -> None:
        self._outstanding_orders = count

    def set_unknown_commands(self, count: int) -> None:
        self._unknown_commands = count

    def evaluate_quote(
        self,
        fair: FairPrice,
        local: MarketSnapshot,
        inventory: float,
        requested_qty: float,
        now_ms: int,
    ) -> RiskDecision:
        reason = "APPROVED"
        approved = True
        fair_age = max(0, now_ms - fair.ts_receive)
        if not fair.trusted or fair.price is None:
            approved, reason = False, "FAIR_UNTRUSTED"
        elif fair_age > self.limits.max_hedge_timeout_ms:
            approved, reason = False, "FAIR_STALE"
        elif not local.source_health.is_healthy(now_ms):
            approved, reason = False, "LOCAL_VENUE_UNHEALTHY"
        elif abs(inventory) + requested_qty > self.limits.max_position_qty:
            approved, reason = False, "POSITION_LIMIT"
        elif requested_qty * (local.mid or 0.0) > self.limits.max_order_notional:
            approved, reason = False, "ORDER_NOTIONAL_LIMIT"
        elif self._outstanding_orders >= self.limits.max_outstanding_orders:
            approved, reason = False, "OUTSTANDING_ORDER_LIMIT"
        elif self._unknown_commands > self.limits.max_unknown_commands:
            approved, reason = False, "UNKNOWN_COMMANDS"
        elif self.breaker.is_tripped(CircuitScope.VENUE, local.venue.value) or self.breaker.is_tripped(CircuitScope.SYMBOL, local.canonical_symbol):
            approved, reason = False, "CIRCUIT_BREAKER"
        return RiskDecision(new_id("risk"), approved, reason, requested_qty if approved else 0.0, min(self.limits.max_order_notional, requested_qty * (local.mid or 0.0)), fair_age, local.source_health.status.value, inventory, 0.0, self.config_version)

    def evaluate_hedge(
        self,
        exposure: UnhedgedExposure,
        hedge_health: SourceHealth,
        now_ms: int,
    ) -> RiskDecision:
        approved = True
        reason = "HEDGE_APPROVED"
        if exposure.residual_notional > self.limits.max_unhedged_notional:
            approved, reason = False, "UNHEDGED_NOTIONAL_LIMIT"
        elif exposure.age_ms > self.limits.max_unhedged_age_ms:
            approved, reason = False, "UNHEDGED_AGE_LIMIT"
        elif not hedge_health.is_healthy(now_ms):
            approved, reason = False, "HEDGE_VENUE_UNHEALTHY"
        elif self.breaker.is_tripped(CircuitScope.GLOBAL, "GLOBAL"):
            approved, reason = False, "GLOBAL_CIRCUIT_BREAKER"
        return RiskDecision(new_id("risk"), approved, reason, abs(exposure.residual_qty) if approved else 0.0, exposure.residual_notional if approved else 0.0, None, hedge_health.status.value, 0.0, exposure.residual_notional, self.config_version)

    def trip_for(self, scope: CircuitScope, key: str, reason: str, ts: int) -> None:
        self.breaker.trip(scope, key, reason, ts)
        if scope is CircuitScope.GLOBAL:
            self._unknown_commands = max(self._unknown_commands, self.limits.max_unknown_commands + 1)
