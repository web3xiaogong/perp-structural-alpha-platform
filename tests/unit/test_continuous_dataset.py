import json

from perp_alpha.domain.enums import Venue
from perp_alpha.market_data.continuous import (
    ContinuousResearchCollector,
    DatasetObservation,
    GenericNautilusDatasetParser,
    NautilusDatasetStreamSource,
    build_quality_report,
)
from perp_alpha.market_data.windowed import verify_continuous_retention


class Source:
    def __init__(self, dataset: str, venue: Venue, sequence_required: bool = True) -> None:
        self.dataset, self.venue, self.symbol = dataset, venue, "BTC-PERP"
        self.sequence_required = sequence_required
        self.sequence = 0

    def fetch(self, receive_ts=None):
        self.sequence += 1
        ts = receive_ts or 1000
        return DatasetObservation(
            self.dataset,
            self.venue,
            self.symbol,
            ts,
            ts,
            self.sequence if self.sequence_required else None,
            {"value": self.sequence},
            sequence_required=self.sequence_required,
        )


def test_continuous_collector_writes_dataset_layers_and_manifest(tmp_path):
    sources = [Source("l2", Venue.LIGHTER), Source("funding", Venue.BINANCE, sequence_required=False)]
    manifest = ContinuousResearchCollector(tmp_path, sources, slug="fixture", expected_datasets=("l2", "funding")).run(iterations=2)
    assert manifest["health_ready"] is True
    assert manifest["research_only"] is True
    assert manifest["orders_submitted"] is False
    assert manifest["missing_sources"] == []
    assert (tmp_path / "bronze" / "fixture" / "lighter" / "l2").exists()
    normalized = next((tmp_path / "normalized" / "fixture" / "lighter" / "l2").rglob("records.jsonl"))
    record = json.loads(normalized.read_text(encoding="utf-8").splitlines()[0])
    assert record["sequence_required"] is True
    assert record["available_at"] is None


def test_continuous_collector_blocks_sequence_gap(tmp_path):
    source = Source("trades", Venue.BINANCE)
    collector = ContinuousResearchCollector(tmp_path, [source], expected_datasets=("trades",))
    collector.collect_once(1000)
    source.sequence = 4
    manifest = collector.run(iterations=1)
    assert manifest["health_ready"] is False
    assert manifest["sequence_gaps"] == 1


def test_engine_validated_batch_sequence_is_preserved_without_local_gap_inference(tmp_path):
    collector = ContinuousResearchCollector(
        tmp_path,
        [Source("l2", Venue.BINANCE, sequence_required=False)],
        expected_datasets=("l2",),
    )
    first = DatasetObservation(
        "l2", Venue.BINANCE, "BTC-PERP", 1000, 1001, 1_000_000, {"u": 1_000_000}, sequence_required=False
    )
    second = DatasetObservation(
        "l2", Venue.BINANCE, "BTC-PERP", 1002, 1003, 1_000_079, {"u": 1_000_079}, sequence_required=False
    )
    assert collector.ingest(first)
    assert collector.ingest(second)
    manifest = collector.finalize(metadata={"native_sequence_validation": True})
    assert manifest["sequence_gaps"] == 0
    records = list((tmp_path / "normalized" / "perp_structural_alpha" / "binance" / "l2").rglob("records.jsonl"))
    assert len(records) == 1
    rows = [json.loads(line) for line in records[0].read_text(encoding="utf-8").splitlines()]
    assert [row["sequence"] for row in rows] == [1_000_000, 1_000_079]


def test_continuous_retention_replay_validates_manifest_paths_and_partitions(tmp_path):
    source = Source("l2", Venue.BINANCE)
    ContinuousResearchCollector(tmp_path, [source], slug="windowed", expected_datasets=("l2",)).run(iterations=2)
    report = verify_continuous_retention(
        tmp_path,
        slug="windowed",
        expected_venues=(Venue.BINANCE,),
        expected_datasets=("l2",),
    )
    assert report.healthy
    assert report.manifest_count == 1
    assert report.quality_report_count == 1
    assert report.records == 2
    assert report.malformed_records == 0
    assert report.missing_sources == ()
    assert report.retention_healthy
    assert report.replay_healthy


def test_generic_parser_and_stream_preserve_session_and_payload():
    parser = GenericNautilusDatasetParser("trades", Venue.HYPERLIQUID, "BTC")
    parsed = parser.parse({"coin": "BTC", "time": 1000, "seq": 9, "px": "100", "side": "B"}, 1001)
    assert parsed.sequence == 9
    assert parsed.payload["px"] == "100"

    class Stream:
        def __init__(self):
            self.events = iter([{"coin": "BTC", "time": 1000, "seq": 9}, {"coin": "BTC", "time": 1001, "seq": 10}])

        def connect(self):
            return None

        def recv(self, timeout_s=None):
            return next(self.events)

        def close(self):
            return None

    source = NautilusDatasetStreamSource(parser, Stream)
    first = source.fetch(1001)
    second = source.fetch(1002)
    assert first.session_id == second.session_id
    assert second.sequence == 10


def test_quality_report_keeps_per_venue_fee_and_metadata_gates_conservative():
    report = build_quality_report(
        {
            "session_id": "s",
            "resolved_data_root": r"E:\\CryptoResearchDataLake",
            "venues": ["lighter", "binance"],
            "counts": {"fees": 1, "funding": 2, "instrument_metadata": 1},
            "failures": {"fees": 0, "funding": 0, "instrument_metadata": 0},
            "source_counts": {
                "lighter:fees:BTC-PERP": 1,
                "lighter:funding:BTC-PERP": 1,
                "binance:funding:BTC-PERP": 1,
                "binance:instrument_metadata:BTC-PERP": 1,
            },
            "source_failures": {},
            "missing_sources": ["binance:fees:BTC-PERP"],
            "missing_datasets": [],
            "sequence_gaps": 0,
            "unknown_health_records": 0,
        }
    )
    assert report["fee_status"] == "BLOCKED"
    assert report["funding_status"] == "PASS"
    assert report["metadata_status"] == "BLOCKED"
    assert report["categories"]["fees"]["per_venue"]["binance"]["status"] == "BLOCKED"
