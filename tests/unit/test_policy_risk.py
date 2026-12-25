from perp_alpha.domain.enums import QuoteSide, Venue
from perp_alpha.domain.models import MarketSnapshot, SourceHealth, FairPrice
from perp_alpha.domain.enums import HealthStatus
from perp_alpha.risk.gate import RiskGate
from perp_alpha.strategy.maker.policy import OneSidedMakerPolicy


def snap(mid: float) -> MarketSnapshot:
    return MarketSnapshot(Venue.LIGHTER, "BTC-PERP", 1000, 1000, 1, mid - 1, mid + 1, 2, 2, mid, mid, source_health=SourceHealth(HealthStatus.HEALTHY, 1000, 1000))


def fair(price: float) -> FairPrice:
    return FairPrice("BTC-PERP", price, 1.0, (), 1.0, 1000, 1000, "fair-v1", True)


def test_one_sided_policy_quotes_bid_when_local_is_below_fair():
    local = snap(99_940)
    risk = RiskGate().evaluate_quote(fair(100_000), local, 0.0, 0.001, 1000)
    decision = OneSidedMakerPolicy().decide(fair(100_000), local, risk, now_ms=1000)
    assert decision.side is QuoteSide.BID_ONLY
    assert decision.price == local.bid


def test_risk_gate_blocks_stale_or_unhealthy_local():
    local = MarketSnapshot(Venue.LIGHTER, "BTC-PERP", 1000, 1000, 1, 99, 101, 1, 1, 100, 100, source_health=SourceHealth(HealthStatus.DISCONNECTED, 1000, 1000))
    decision = RiskGate().evaluate_quote(fair(100), local, 0.0, 0.001, 1000)
    assert decision.approved is False
    assert decision.reason_code == "LOCAL_VENUE_UNHEALTHY"
