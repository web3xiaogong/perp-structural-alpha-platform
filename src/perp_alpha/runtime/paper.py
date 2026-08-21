from __future__ import annotations

from dataclasses import asdict

from perp_alpha.domain.enums import ExecutionStatus, QuoteSide
from perp_alpha.domain.ids import deterministic_client_order_id, new_id
from perp_alpha.domain.models import FillReceipt, MarketSnapshot
from perp_alpha.execution.coordinator import ExecutionCoordinator
from perp_alpha.runtime.shadow import ShadowRuntime


class PaperRuntime:
    """Shadow decision path plus deterministic local paper fills."""

    def __init__(self, shadow: ShadowRuntime, coordinator: ExecutionCoordinator) -> None:
        self.shadow = shadow
        self.coordinator = coordinator

    def step(self, external_snapshots: list[MarketSnapshot], local: MarketSnapshot, inventory: float, now_ms: int) -> dict:
        fair, feature, risk, quote = self.shadow.evaluate_objects(external_snapshots, local, inventory, now_ms)
        result = {"fair": asdict(fair), "features": asdict(feature), "risk": asdict(risk), "quote": asdict(quote), "paper": True, "orders_submitted": False}
        if quote.side not in {QuoteSide.BID_ONLY, QuoteSide.ASK_ONLY} or not risk.approved or quote.price is None:
            return result
        side = "buy" if quote.side is QuoteSide.BID_ONLY else "sell"
        intent_id = new_id("paper_intent")
        from perp_alpha.domain.models import OrderIntent

        intent = OrderIntent(
            intent_id=intent_id,
            strategy_id="PAPER_MAKER",
            causal_parent_id=None,
            venue=local.venue,
            symbol=local.canonical_symbol,
            side=side,
            quantity=quote.quantity,
            limit_price=quote.price,
            post_only=True,
            reduce_only=False,
            client_order_id=deterministic_client_order_id("PAPER", intent_id, local.venue.value, 0),
            created_at=now_ms,
            expires_at=now_ms + quote.ttl_ms,
            policy_version="paper-v1",
            risk_decision_id=risk.risk_decision_id,
        )
        outcome = self.coordinator.submit_maker(intent, now_ms, risk)
        result["orders_submitted"] = True
        result["paper_order"] = {"status": outcome.status.value, "order_id": outcome.venue_order_id}
        if outcome.status in {ExecutionStatus.FILLED, ExecutionStatus.PARTIAL}:
            fill = FillReceipt(
                fill_id=new_id("paper_fill"),
                venue=local.venue,
                venue_trade_id=outcome.venue_trade_id,
                order_id=outcome.venue_order_id or "unknown",
                client_order_id=intent.client_order_id,
                symbol=local.canonical_symbol,
                side=side,
                price=quote.price,
                quantity=quote.quantity,
                fee=0.0,
                ts_exchange=now_ms,
                ts_receive=now_ms,
                maker_taker="maker",
                raw_receipt_hash=new_id("paper_receipt"),
            )
            hedge = self.coordinator.handle_maker_fill(fill, now_ms, local.source_health)
            result["paper_fill"] = asdict(fill)
            result["hedge_intent"] = asdict(hedge) if hedge is not None else None
        return result
