from __future__ import annotations

from dataclasses import asdict

from perp_alpha.domain.models import MarketSnapshot
from perp_alpha.fair.engine import CompositeFairEngine
from perp_alpha.features.engine import FeatureEngine
from perp_alpha.risk.gate import RiskGate
from perp_alpha.strategy.maker.policy import OneSidedMakerPolicy


class ShadowRuntime:
    """Real-data-compatible quote decision path with no order side effects."""

    def __init__(
        self,
        fair_engine: CompositeFairEngine,
        features: FeatureEngine,
        risk: RiskGate,
        policy: OneSidedMakerPolicy,
    ) -> None:
        self.fair_engine = fair_engine
        self.features = features
        self.risk = risk
        self.policy = policy

    def evaluate(
        self,
        external_snapshots: list[MarketSnapshot],
        local: MarketSnapshot,
        inventory: float,
        now_ms: int,
    ) -> dict:
        fair, feature, risk, quote = self.evaluate_objects(external_snapshots, local, inventory, now_ms)
        return {"fair": asdict(fair), "features": asdict(feature), "risk": asdict(risk), "quote": asdict(quote), "synthetic": True, "orders_submitted": False}

    def evaluate_objects(
        self,
        external_snapshots: list[MarketSnapshot],
        local: MarketSnapshot,
        inventory: float,
        now_ms: int,
    ):
        fair = self.fair_engine.compute(external_snapshots, now_ms, local.canonical_symbol)
        external = external_snapshots[0] if external_snapshots else local
        feature = self.features.update(external, local, fair)
        risk = self.risk.evaluate_quote(fair, local, inventory, 0.001, now_ms)
        quote = self.policy.decide(fair, local, risk, feature, now_ms)
        return fair, feature, risk, quote
