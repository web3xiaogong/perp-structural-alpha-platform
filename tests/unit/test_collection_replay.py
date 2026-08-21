import json

from perp_alpha.domain.enums import Venue
from perp_alpha.adapters.nautilus_bridge import PinnedNautilusBridge
from perp_alpha.market_data.collector import NautilusSnapshotSource, PublicMarketCollector
from perp_alpha.market_data.normalizer import RawMarketEvent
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
