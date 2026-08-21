import json

from perp_alpha.domain.enums import Venue
from perp_alpha.adapters.nautilus_bridge import PinnedNautilusBridge
from perp_alpha.market_data.collector import (
    BinanceDepthEventParser,
    HyperliquidL2EventParser,
    LighterBookEventParser,
    NautilusSequenceStreamSource,
    NautilusSnapshotSource,
    PublicMarketCollector,
)
from perp_alpha.market_data.normalizer import MarketDataNormalizer, RawMarketEvent
from perp_alpha.market_data.replay import MarketReplay


class FixtureSource:
    venue = Venue.BINANCE
    symbol = "BTCUSDT"

    def __init__(self) -> None:
        self.sequence = 0

    def fetch(self, receive_ts: int | None = None) -> RawMarketEvent:
        self.sequence += 1
        ts = receive_ts or 1000
        return RawMarketEvent(self.venue, self.symbol, ts, ts, self.sequence, 99.0, 101.0, 2.0, 2.0)


def test_public_collector_writes_receipts_and_replay_is_healthy(tmp_path):
    manifest = PublicMarketCollector(tmp_path, [FixtureSource()]).run(iterations=2)
    assert manifest["resolved_data_root"] == str(tmp_path)
    path = next((tmp_path / "normalized").rglob("snapshots.jsonl"))
    report = MarketReplay().run(path)
    assert report.records == 2
    assert report.valid_records == 2
    assert report.sequence_gaps == 0
    assert report.healthy is True


def test_replay_marks_malformed_receipt_blocked(tmp_path):
    path = tmp_path / "bad.jsonl"
    path.write_text(json.dumps({"snapshot": {"venue": "binance"}}) + "\n", encoding="utf-8")
    report = MarketReplay().run(path)
    assert report.malformed_records == 1
    assert report.healthy is False


def test_nautilus_snapshot_source_preserves_sequence():
    bridge = PinnedNautilusBridge(Venue.LIGHTER)
    source = NautilusSnapshotSource(bridge, "BTC-PERP", lambda: {"instrument_id": "BTC-PERP", "ts_event": 1000, "ts_init": 1001, "seq": 7, "bid_price": 99.0, "ask_price": 101.0, "bid_size": 2.0, "ask_size": 2.0})
    event = source.fetch(1002)
    assert event.venue is Venue.LIGHTER
    assert event.sequence == 7
    assert event.ts_receive == 1002


def test_sequence_stream_reconnects_with_new_session_without_false_gap(tmp_path):
    class Stream:
        def __init__(self, events):
            self.events = iter(events)
            self.closed = False

        def connect(self):
            return None

        def recv(self, timeout_s=None):
            value = next(self.events)
            if isinstance(value, Exception):
                raise value
            return value

        def close(self):
            self.closed = True

    streams = iter([
        Stream([{"instrument_id": "BTC-PERP", "ts_event": 1000, "seq": 10, "bid_price": 99.0, "ask_price": 101.0, "bid_size": 1.0, "ask_size": 1.0}, ConnectionError("drop")]),
        Stream([{"instrument_id": "BTC-PERP", "ts_event": 1002, "seq": 1, "bid_price": 99.0, "ask_price": 101.0, "bid_size": 1.0, "ask_size": 1.0}]),
    ])
    source = NautilusSequenceStreamSource(
        PinnedNautilusBridge(Venue.LIGHTER),
        LighterBookEventParser(),
        lambda: next(streams),
    )
    collector = PublicMarketCollector(tmp_path, [source])
    manifest = collector.run(iterations=3)
    assert manifest["health_ready"] is False  # the disconnect itself blocks the session
    path = next((tmp_path / "normalized").rglob("snapshots.jsonl"))
    report = MarketReplay().run(path)
    assert report.records == 2
    assert report.sequence_gaps == 0
    assert report.unknown_health_records == 0


def test_sequence_event_parsers_preserve_venue_ids_and_unknowns():
    binance = BinanceDepthEventParser().parse(
        {"e": "depthUpdate", "E": 1000, "s": "BTCUSDT", "u": 42, "pu": 41, "b": [["99", "2"]], "a": [["101", "3"]]},
        1001,
    )
    assert binance["sequence"] == 42
    assert binance["previous_sequence"] == 41
    assert binance["bid"] == 99.0
    hyperliquid = HyperliquidL2EventParser().parse(
        {"channel": "l2Book", "data": {"coin": "BTC", "time": 1000, "levels": [[{"px": "99", "sz": "2"}], [{"px": "101", "sz": "3"}]]}},
        1001,
    )
    assert hyperliquid["sequence"] is None
    assert LighterBookEventParser().parse({"seq": 7, "bid_price": 99, "ask_price": 101}, 1001)["sequence"] == 7


def test_previous_sequence_pointer_allows_batched_binance_updates():
    normalizer = MarketDataNormalizer()
    first = normalizer.normalize(RawMarketEvent(Venue.BINANCE, "BTCUSDT", 1, 1, 100, 99, 101, previous_sequence=99))
    second = normalizer.normalize(RawMarketEvent(Venue.BINANCE, "BTCUSDT", 2, 2, 105, 99, 101, previous_sequence=100))
    assert first.source_health.status.value == "HEALTHY"
    assert second.source_health.status.value == "HEALTHY"
    assert second.source_health.gap_count == 0


def test_multi_venue_replay_gate_requires_all_three_venues(tmp_path):
    class Source:
        def __init__(self, venue, symbol):
            self.venue, self.symbol, self.sequence = venue, symbol, 0

        def fetch(self, receive_ts=None):
            self.sequence += 1
            ts = receive_ts or 1000
            return RawMarketEvent(self.venue, self.symbol, ts, ts, self.sequence, 99.0, 101.0, 1.0, 1.0)

    collector = PublicMarketCollector(tmp_path, [
        Source(Venue.LIGHTER, "BTC-PERP"), Source(Venue.BINANCE, "BTCUSDT"), Source(Venue.HYPERLIQUID, "BTC"),
    ])
    collector.run(iterations=2)
    paths = list((tmp_path / "normalized").rglob("snapshots.jsonl"))
    report = MarketReplay().run_many(paths)
    assert report.healthy is True
    assert report.missing_venues == ()
