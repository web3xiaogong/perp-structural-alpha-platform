from perp_alpha.domain.enums import Venue
from perp_alpha.fair.engine import CompositeFairEngine
from perp_alpha.features.engine import FeatureEngine
from perp_alpha.market_data.normalizer import MarketDataNormalizer, RawMarketEvent
from perp_alpha.risk.gate import RiskGate
from perp_alpha.runtime.shadow import ShadowRuntime
from perp_alpha.strategy.maker.policy import OneSidedMakerPolicy


def test_shadow_produces_quote_without_order_side_effects():
    now = 1000
    normalizer = MarketDataNormalizer()
    external = [
        normalizer.normalize(RawMarketEvent(Venue.BINANCE, "BTCUSDT", now, now, 1, 99_999, 100_001, 5, 5)),
        normalizer.normalize(RawMarketEvent(Venue.HYPERLIQUID, "BTC", now, now, 1, 100_000, 100_002, 5, 5)),
    ]
    local = normalizer.normalize(RawMarketEvent(Venue.LIGHTER, "BTC-PERP", now, now, 1, 99_899, 99_901, 2, 2))
    result = ShadowRuntime(CompositeFairEngine(), FeatureEngine(), RiskGate(), OneSidedMakerPolicy()).evaluate(external, local, 0.0, now)
    assert result["orders_submitted"] is False
    assert result["synthetic"] is True
    assert result["quote"]["side"].value == "BID_ONLY"
