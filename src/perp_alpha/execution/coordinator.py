from __future__ import annotations

from dataclasses import dataclass

from perp_alpha.domain.enums import CircuitScope, ExecutionStatus
from perp_alpha.domain.ids import deterministic_client_order_id, new_id
from perp_alpha.domain.models import FillReceipt, HedgeIntent, HedgeReceipt, OrderIntent, RiskDecision, UnhedgedExposure
from perp_alpha.ledger.repository import LedgerRepository
from perp_alpha.risk.gate import RiskGate
from .canary import ControlledLiveCanary
from .adapter import ExecutionAdapter


@dataclass(frozen=True)
class CommandOutcome:
    status: ExecutionStatus
    venue_order_id: str | None
    venue_trade_id: str | None
    reason: str | None = None


class ExecutionCoordinator:
    """Causal order/fill/hedge coordinator; no blind retries on UNKNOWN."""

    def __init__(
        self,
        ledger: LedgerRepository,
        risk: RiskGate,
        maker: ExecutionAdapter,
        hedge: ExecutionAdapter,
        canary: ControlledLiveCanary | None = None,
    ) -> None:
        self.ledger = ledger
        self.risk = risk
        self.maker = maker
        self.hedge = hedge
        self.canary = canary

    def submit_maker(self, intent: OrderIntent, now_ms: int, risk_decision: RiskDecision | None = None) -> CommandOutcome:
        if risk_decision is None or not risk_decision.approved:
            raise PermissionError("maker dispatch requires an approved RiskDecision; coordinator cannot bypass RiskGate")
        if self.canary is not None:
            self.canary.require_armed()
        self.ledger.record_risk_decision(risk_decision, now_ms)
        self.ledger.insert_order_intent(intent)
        self.ledger.insert_order_attempt(intent.intent_id, "submit_maker", 0, "PENDING", {"client_order_id": intent.client_order_id}, now_ms)
        order = self.maker.submit(intent)
        self.ledger.insert_order_attempt(intent.intent_id, "submit_maker_result", 0, order.status.value, order.__dict__, now_ms)
        self.ledger.update_order_status(intent.intent_id, order.status.value)
        self.risk.set_unknown_commands(self.risk_unknown_count())
        return CommandOutcome(order.status, order.order_id, order.venue_trade_id, order.reason)

    def handle_maker_fill(self, fill: FillReceipt, now_ms: int, hedge_health) -> HedgeIntent | None:
        inserted = self.ledger.record_fill(fill)
        if not inserted:
            return None
        side = "sell" if fill.side.lower() == "buy" else "buy"
        hedge_intent = HedgeIntent(
            hedge_intent_id=new_id("hedge"),
            parent_fill_id=fill.fill_id,
            parent_venue_trade_id=fill.venue_trade_id,
            symbol=fill.symbol,
            hedge_venue=self.hedge.venue,
            side=side,
            quantity=fill.quantity,
            urgency="normal",
            max_slippage_bps=self.risk.limits.max_hedge_slippage_bps,
            deadline=now_ms + self.risk.limits.max_hedge_timeout_ms,
            retry_budget=0,
            created_at=now_ms,
        )
        if not self.ledger.insert_hedge_intent(hedge_intent):
            return None
        exposure = UnhedgedExposure(fill.symbol, fill.quantity, 0.0, fill.quantity, fill.price * fill.quantity, 0)
        decision = self.risk.evaluate_hedge(exposure, hedge_health, now_ms)
        self.ledger.record_risk_decision(decision, now_ms)
        if not decision.approved:
            self.risk.trip_for(CircuitScope.SYMBOL, fill.symbol, decision.reason_code, now_ms)
            return hedge_intent
        self.submit_hedge(hedge_intent, now_ms)
        return hedge_intent

    def submit_hedge(self, hedge_intent: HedgeIntent, now_ms: int, attempt: int = 0) -> HedgeReceipt:
        if self.canary is not None:
            self.canary.require_armed()
        client_id = deterministic_client_order_id("HEDGE", hedge_intent.hedge_intent_id, self.hedge.venue.value, attempt)
        order_intent = OrderIntent(
            intent_id=new_id("order"),
            strategy_id="HEDGE_COORDINATOR",
            causal_parent_id=hedge_intent.parent_fill_id,
            venue=self.hedge.venue,
            symbol=hedge_intent.symbol,
            side=hedge_intent.side,
            quantity=hedge_intent.quantity,
            limit_price=None,
            post_only=False,
            reduce_only=False,
            client_order_id=client_id,
            created_at=now_ms,
            expires_at=hedge_intent.deadline,
            policy_version="hedge-v1",
            risk_decision_id="deferred",
        )
        self.ledger.insert_hedge_attempt(hedge_intent.hedge_intent_id, attempt, client_id, "PENDING", {"intent": order_intent.__dict__}, now_ms)
        order = self.hedge.submit(order_intent)
        status = order.status
        receipt = HedgeReceipt(hedge_intent.hedge_intent_id, client_id, order.order_id, order.venue_trade_id, hedge_intent.quantity, order.filled_qty, order.avg_price, None, status, now_ms, now_ms if status is not ExecutionStatus.UNKNOWN else None, now_ms if status is ExecutionStatus.FILLED else None, order.reason)
        attempt_row = self.ledger.insert_hedge_attempt(hedge_intent.hedge_intent_id, attempt, client_id, status.value, order.__dict__, now_ms)
        self.ledger.record_hedge_receipt(attempt_row, receipt)
        if status is ExecutionStatus.UNKNOWN:
            self.risk.set_unknown_commands(self.risk_unknown_count() + 1)
        return receipt

    def reconcile_unknown_hedge(self, hedge_intent: HedgeIntent, client_order_id: str, now_ms: int) -> CommandOutcome:
        order = self.hedge.query(client_order_id)
        if order is None:
            return CommandOutcome(ExecutionStatus.UNKNOWN, None, None, "not_found_is_not_proof_of_not_submitted")
        return CommandOutcome(order.status, order.order_id, order.venue_trade_id, order.reason)

    def risk_unknown_count(self) -> int:
        return len([row for row in self.ledger.unresolved_hedges() if row["status"] == ExecutionStatus.UNKNOWN.value])
