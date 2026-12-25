from perp_alpha.domain.enums import HealthStatus, Venue
from perp_alpha.fair.engine import CompositeFairEngine, FairEngineConfig
from perp_alpha.market_data.normalizer import MarketDataNormalizer, RawMarketEvent


def event(venue: Venue, ts: int, mid: float, seq: int = 1):
    return RawMarketEvent(venue, "BTCUSDT" if venue is Venue.BINANCE else "BTC", ts, ts, seq, mid - 1, mid + 1, 2, 2)


def test_normalizer_preserves_exchange_receive_and_computes_microprice():
    snapshot = MarketDataNormalizer().normalize(
        RawMarketEvent(Venue.BINANCE, "BTCUSDT", 1000, 1100, 7, 100.0, 102.0, 3.0, 1.0)
    )
    assert snapshot.canonical_symbol == "BTC-PERP"
    assert snapshot.ts_exchange == 1000
    assert snapshot.ts_receive == 1100
    assert snapshot.microprice == 101.5
    assert snapshot.source_health.status is HealthStatus.HEALTHY


def test_fair_requires_two_healthy_external_contributors():
    normalizer = MarketDataNormalizer()
    binance = normalizer.normalize(event(Venue.BINANCE, 1000, 100_000))
    hl = normalizer.normalize(event(Venue.HYPERLIQUID, 1000, 100_002))
    fair = CompositeFairEngine().compute([binance, hl], 1000)
    assert fair.trusted is True
    assert fair.price is not None
    assert fair.dispersion_bps < 1


def test_fair_fails_closed_on_stale_source():
    normalizer = MarketDataNormalizer()
    binance = normalizer.normalize(event(Venue.BINANCE, 1000, 100_000))
    hl = normalizer.normalize(event(Venue.HYPERLIQUID, 1000, 100_002))
    fair = CompositeFairEngine(FairEngineConfig(max_age_ms=10)).compute([binance, hl], 1001 + 10)
    assert fair.trusted is False
    assert fair.price is None


def test_sequence_gap_is_not_healthy():
    normalizer = MarketDataNormalizer()
    normalizer.normalize(event(Venue.BINANCE, 1000, 100_000, 1))
    snapshot = normalizer.normalize(event(Venue.BINANCE, 1001, 100_001, 3))
    assert snapshot.source_health.status is HealthStatus.SEQUENCE_GAP
    assert snapshot.source_health.is_healthy(1001) is False
