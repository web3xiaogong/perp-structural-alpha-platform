from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol, Sequence

from perp_alpha.domain.enums import HealthStatus, Venue
from perp_alpha.domain.models import utc_now_ms
from perp_alpha.market_data.health import HealthTracker
from perp_alpha.storage.paths import StoragePaths


@dataclass(frozen=True)
class DatasetObservation:
    """One append-only research observation with explicit PIT timestamps."""

    dataset: str
    venue: Venue
    symbol: str
    ts_exchange: int | None
    ts_receive: int
    sequence: int | None
    payload: Mapping[str, Any]
    session_id: str | None = None
    previous_sequence: int | None = None
    available_at: int | None = None
    sequence_required: bool = True


class ResearchDatasetSource(Protocol):
    dataset: str
    venue: Venue
    symbol: str

    def fetch(self, receive_ts: int | None = None) -> DatasetObservation: ...


class DatasetEventParser(Protocol):
    dataset: str
    venue: Venue
    symbol: str

    def parse(self, payload: Any, receive_ts: int) -> DatasetObservation: ...


class GenericNautilusDatasetParser:
    """Extract a dataset observation from a pinned Nautilus event/report.

    This parser deliberately keeps the complete JSON-safe payload. Venue
    adapters can add richer parsers later without changing storage contracts.
    Missing sequence/timestamps remain ``None`` and therefore block the data
    readiness gate rather than being inferred.
    """

    def __init__(self, dataset: str, venue: Venue, symbol: str, sequence_required: bool = True) -> None:
        self.dataset = dataset
        self.venue = venue
        self.symbol = symbol
        self.sequence_required = sequence_required

    @classmethod
    def snapshot(cls, dataset: str, venue: Venue, symbol: str) -> "GenericNautilusDatasetParser":
        parser = cls(dataset, venue, symbol, sequence_required=False)
        parser.sequence_required = False
        return parser

    def parse(self, payload: Any, receive_ts: int) -> DatasetObservation:
        values = _mapping(payload)
        ts_exchange = _int_or_none(_first(values, "ts_exchange", "ts_event", "timestamp", "E", "time"))
        sequence = _int_or_none(_first(values, "sequence", "seq", "update_id", "u"))
        previous = _int_or_none(_first(values, "previous_sequence", "prev_sequence", "pu"))
        # ``instrument_id`` is retained in the payload as venue-qualified
        # provenance; it is not the configured research symbol.  Falling back
        # to it made native source keys drift (e.g. BTCUSDT-PERP.BINANCE) and
        # falsely reported missing venue coverage.
        symbol = str(_first(values, "symbol", "coin", default=self.symbol))
        event_payload = _json_safe(values)
        return DatasetObservation(
            dataset=self.dataset,
            venue=self.venue,
            symbol=symbol,
            ts_exchange=ts_exchange,
            ts_receive=receive_ts,
            sequence=sequence,
            payload=event_payload,
            previous_sequence=previous,
            available_at=_int_or_none(_first(values, "available_at")),
            sequence_required=self.sequence_required,
        )


class NautilusDatasetStreamSource:
    """Continuously fetch one dataset event from an injected Nautilus stream."""

    def __init__(
        self,
        parser: DatasetEventParser,
        stream_factory: Callable[[], Any],
        timeout_s: float = 10.0,
    ) -> None:
        self.parser = parser
        self.dataset = parser.dataset
        self.venue = parser.venue
        self.symbol = parser.symbol
        self.stream_factory = stream_factory
        self.timeout_s = timeout_s
        self._stream: Any | None = None
        self._session_counter = 0
        self.session_id: str | None = None

    def fetch(self, receive_ts: int | None = None) -> DatasetObservation:
        receive = receive_ts or utc_now_ms()
        self._ensure_connected()
        try:
            payload = _recv(self._stream, self.timeout_s)
            if payload is None:
                raise ConnectionError("dataset stream returned no event")
            parsed = self.parser.parse(payload, receive)
            return DatasetObservation(
                dataset=parsed.dataset,
                venue=parsed.venue,
                symbol=parsed.symbol,
                ts_exchange=parsed.ts_exchange,
                ts_receive=parsed.ts_receive,
                sequence=parsed.sequence,
                payload=parsed.payload,
                session_id=self.session_id,
                previous_sequence=parsed.previous_sequence,
                available_at=parsed.available_at,
                sequence_required=parsed.sequence_required,
            )
        except Exception:
            self._disconnect()
            raise

    def close(self) -> None:
        self._disconnect()

    def _ensure_connected(self) -> None:
        if self._stream is not None:
            return
        stream = self.stream_factory()
        try:
            connect = getattr(stream, "connect", None)
            if callable(connect):
                connect()
        except Exception:
            close = getattr(stream, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:
                    pass
            raise
        self._stream = stream
        self._session_counter += 1
        self.session_id = f"{self.venue.value}-{self.dataset}-stream-{self._session_counter}-{utc_now_ms()}"

    def _disconnect(self) -> None:
        stream, self._stream = self._stream, None
        if stream is None:
            return
        close = getattr(stream, "close", None)
        if callable(close):
            try:
                close()
            except Exception:
                pass


@dataclass(frozen=True)
class ContinuousDatasetReport:
    manifest_path: str
    records: int
    valid_records: int
    failures: int
    sequence_gaps: int
    unknown_health_records: int
    datasets: tuple[str, ...]
    venues: tuple[str, ...]
    health_ready: bool


class ContinuousResearchCollector:
    """Bounded supervisor for append-only multi-dataset research collection."""

    def __init__(
        self,
        root: str | Path,
        sources: Sequence[ResearchDatasetSource],
        *,
        slug: str = "perp_structural_alpha",
        expected_datasets: tuple[str, ...] | None = None,
    ) -> None:
        if not sources:
            raise ValueError("continuous collector requires at least one source")
        self.paths = StoragePaths(Path(root), slug=slug)
        self.paths.ensure()
        self.sources = list(sources)
        self.expected_datasets = tuple(expected_datasets or sorted({source.dataset for source in sources}))
        self.started_at = utc_now_ms()
        self.session_id = f"continuous-{self.started_at}"
        self.counts: dict[str, int] = {source.dataset: 0 for source in sources}
        self.failures: dict[str, int] = {source.dataset: 0 for source in sources}
        self.source_counts: dict[str, int] = {self._source_key(source): 0 for source in sources}
        self.source_failures: dict[str, int] = {self._source_key(source): 0 for source in sources}
        self.trackers: dict[tuple[Venue, str, str], HealthTracker] = {}
        self.sequence_requirements: dict[tuple[Venue, str, str], bool] = {}

    def collect_once(self, now_ms: int | None = None) -> None:
        receive_ts = now_ms or utc_now_ms()
        for source in self.sources:
            try:
                observation = source.fetch(receive_ts)
                self.ingest(observation)
            except Exception as exc:  # keep other datasets collecting
                self._record_failure(source, receive_ts, exc)

    def run(self, iterations: int = 1, interval_s: float = 0.0) -> dict[str, Any]:
        if iterations <= 0:
            raise ValueError("iterations must be positive; use an external supervisor for unbounded collection")
        for index in range(iterations):
            self.collect_once()
            if index + 1 < iterations and interval_s > 0:
                time.sleep(interval_s)
        return self.finalize()

    def ingest(self, observation: DatasetObservation) -> bool:
        """Ingest one event from a native Nautilus actor callback."""

        key = observation.dataset
        source_key = f"{observation.venue.value}:{observation.dataset}:{observation.symbol}"
        self.counts.setdefault(key, 0)
        self.failures.setdefault(key, 0)
        self.source_counts.setdefault(source_key, 0)
        self.source_failures.setdefault(source_key, 0)
        try:
            self._write_observation(observation)
        except Exception as exc:
            self.failures[key] += 1
            self.source_failures[source_key] += 1
            tracker = self._tracker(observation.venue, observation.dataset, observation.symbol)
            health = tracker.disconnected(f"ingest_error:{type(exc).__name__}")
            self._write_health(observation.venue, observation.dataset, observation.symbol, observation.ts_receive, health, str(exc), observation.session_id or self.session_id)
            return False
        self.counts[key] += 1
        self.source_counts[source_key] += 1
        return True

    def finalize(self, metadata: Mapping[str, Any] | None = None) -> dict[str, Any]:
        finished = utc_now_ms()
        datasets = sorted(dataset for dataset, count in self.counts.items() if count > 0)
        venues = sorted({source.venue.value for source in self.sources})
        tracker_states = list(self.trackers.values())
        gaps = sum(state.state.gap_count for state in tracker_states)
        unknown = sum(
            1
            for key, state in self.trackers.items()
            if self.sequence_requirements.get(key, True) and state.state.status is HealthStatus.UNKNOWN
        )
        missing = [dataset for dataset in self.expected_datasets if self.counts.get(dataset, 0) == 0]
        missing_sources = [key for key, count in self.source_counts.items() if count == 0]
        ready = bool(datasets) and not missing and not missing_sources and not any(self.failures.values()) and gaps == 0 and unknown == 0
        manifest = {
            "schema": "perp-alpha-continuous-dataset-manifest-v1",
            "session_id": self.session_id,
            "started_at": self.started_at,
            "finished_at": finished,
            "resolved_data_root": str(self.paths.root),
            "slug": self.paths.slug,
            "sources": [{"dataset": source.dataset, "venue": source.venue.value, "symbol": source.symbol} for source in self.sources],
            "expected_datasets": list(self.expected_datasets),
            "datasets": datasets,
            "venues": venues,
            "counts": self.counts,
            "failures": self.failures,
            "source_counts": self.source_counts,
            "source_failures": self.source_failures,
            "sequence_gaps": gaps,
            "unknown_health_records": unknown,
            "missing_datasets": missing,
            "missing_sources": missing_sources,
            "health_ready": ready,
            "research_only": True,
            "orders_submitted": False,
        }
        if metadata:
            manifest.update(dict(metadata))
        path = self.paths.health / "manifests" / f"continuous-{self.started_at}.json"
        quality_path = self.paths.health / "reports" / f"continuous-quality-{self.started_at}.json"
        quality = build_quality_report(manifest)
        _append_json(quality_path, quality)
        manifest["quality_report_path"] = str(quality_path)
        _append_json(path, manifest)
        return manifest

    def _record_failure(self, source: ResearchDatasetSource, receive_ts: int, exc: Exception) -> None:
        key = source.dataset
        source_key = self._source_key(source)
        self.failures[key] = self.failures.get(key, 0) + 1
        self.source_failures[source_key] = self.source_failures.get(source_key, 0) + 1
        tracker = self._tracker(source.venue, source.dataset, source.symbol)
        health = tracker.disconnected(f"collector_error:{type(exc).__name__}")
        self._write_health(source.venue, source.dataset, source.symbol, receive_ts, health, str(exc), getattr(source, "session_id", self.session_id))

    def _write_observation(self, observation: DatasetObservation) -> None:
        session_id = observation.session_id or self.session_id
        tracker = self._tracker(observation.venue, observation.dataset, observation.symbol)
        tracker_key = (observation.venue, observation.dataset, observation.symbol)
        self.sequence_requirements[tracker_key] = observation.sequence_required
        health = tracker.on_event(
            observation.ts_exchange or observation.ts_receive,
            observation.ts_receive,
            # Some native feeds expose batch/update IDs which are useful
            # provenance but are not a consecutive counter.  The runtime
            # marks those streams as engine-validated and the local tracker
            # must not infer a gap from ``id != previous + 1``.
            observation.sequence if observation.sequence_required else None,
            session_id,
            observation.previous_sequence,
        )
        date = datetime.fromtimestamp(observation.ts_receive / 1000, tz=timezone.utc).date().isoformat()
        bronze = self.paths.bronze / observation.venue.value / _slug(observation.dataset) / f"date={date}" / "receipts.jsonl"
        normalized = self.paths.normalized / observation.venue.value / _slug(observation.dataset) / f"date={date}" / "records.jsonl"
        record = {
            "schema": "perp-alpha-dataset-record-v1",
            "session_id": session_id,
            "dataset": observation.dataset,
            "venue": observation.venue.value,
            "symbol": observation.symbol,
            "ts_exchange": observation.ts_exchange,
            "ts_receive": observation.ts_receive,
            "available_at": observation.available_at,
            "sequence_required": observation.sequence_required,
            "sequence": observation.sequence,
            "previous_sequence": observation.previous_sequence,
            "payload": dict(observation.payload),
        }
        self._append_json(bronze, {**record, "layer": "bronze"})
        self._append_json(normalized, {**record, "layer": "normalized", "source_health": asdict(health)})
        self._write_health(observation.venue, observation.dataset, observation.symbol, observation.ts_receive, health, health.reason, session_id)

    def _write_health(self, venue: Venue, dataset: str, symbol: str, ts_receive: int, health: Any, reason: str | None, session_id: str) -> None:
        date = datetime.fromtimestamp(ts_receive / 1000, tz=timezone.utc).date().isoformat()
        path = self.paths.health / "coverage" / venue.value / _slug(dataset) / f"date={date}" / "events.jsonl"
        _append_json(path, {
            "schema": "perp-alpha-dataset-health-v1",
            "session_id": session_id,
            "venue": venue.value,
            "dataset": dataset,
            "symbol": symbol,
            "ts_receive": ts_receive,
            "status": health.status.value,
            "gap_count": health.gap_count,
            "disconnect_count": health.disconnect_count,
            "reason": reason,
        })

    def _tracker(self, venue: Venue, dataset: str, symbol: str) -> HealthTracker:
        return self.trackers.setdefault((venue, dataset, symbol), HealthTracker(f"{venue.value}:{dataset}:{symbol}"))

    @staticmethod
    def _source_key(source: ResearchDatasetSource) -> str:
        return f"{source.venue.value}:{source.dataset}:{source.symbol}"

    @staticmethod
    def _append_json(path: Path, payload: dict[str, Any]) -> None:
        _append_json(path, payload)


def _append_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, sort_keys=True, default=_json_default) + "\n")


def build_quality_report(manifest: Mapping[str, Any]) -> dict[str, Any]:
    """Produce a conservative coverage/fee/funding/metadata quality report."""

    counts = manifest.get("counts", {})
    failures = manifest.get("failures", {})
    source_counts = manifest.get("source_counts", {})
    source_failures = manifest.get("source_failures", {})
    categories = ("bbo", "l2", "trades", "mark_index", "funding", "open_interest", "fees", "instrument_metadata")
    venues = sorted({str(item) for item in manifest.get("venues", [])})
    category_report: dict[str, dict[str, Any]] = {}
    for dataset in categories:
        count = int(counts.get(dataset, 0))
        failure = int(failures.get(dataset, 0))
        category_report[dataset] = {
            "records": count,
            "failures": failure,
            "status": "PASS" if count > 0 and failure == 0 else "BLOCKED",
            "per_venue": {
                venue: {
                    "records": sum(
                        int(value)
                        for key, value in source_counts.items()
                        if str(key).split(":", 2)[:2] == [venue, dataset]
                    ),
                    "status": "PASS"
                    if sum(
                        int(value)
                        for key, value in source_counts.items()
                        if str(key).split(":", 2)[:2] == [venue, dataset]
                    ) > 0
                    else "BLOCKED",
                }
                for venue in venues
            },
        }
    strict_status = {
        dataset: "PASS"
        if venues and all(category_report[dataset]["per_venue"][venue]["status"] == "PASS" for venue in venues)
        else "BLOCKED"
        for dataset in ("fees", "funding", "instrument_metadata")
    }
    return {
        "schema": "perp-alpha-continuous-quality-report-v1",
        "session_id": manifest.get("session_id"),
        "resolved_data_root": manifest.get("resolved_data_root"),
        "health_ready": bool(manifest.get("health_ready", False)),
        "research_only": True,
        "orders_submitted": False,
        "sequence_gaps": int(manifest.get("sequence_gaps", 0)),
        "unknown_health_records": int(manifest.get("unknown_health_records", 0)),
        "missing_datasets": list(manifest.get("missing_datasets", [])),
        "missing_sources": list(manifest.get("missing_sources", [])),
        "source_counts": dict(source_counts),
        "source_failures": dict(source_failures),
        "categories": category_report,
        "coverage_status": "PASS" if (
            not manifest.get("missing_sources")
            and not manifest.get("missing_datasets")
            and not any(failures.values())
            and int(manifest.get("sequence_gaps", 0)) == 0
            and int(manifest.get("unknown_health_records", 0)) == 0
            and bool(source_counts)
        ) else "BLOCKED",
        "fee_status": strict_status["fees"],
        "funding_status": strict_status["funding"],
        "metadata_status": strict_status["instrument_metadata"],
    }


def _mapping(value: Any) -> dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    if hasattr(value, "__dict__"):
        return dict(vars(value))
    raise TypeError(f"dataset event must be mapping-like: {type(value).__name__}")


def _json_safe(value: Any) -> dict[str, Any]:
    try:
        json.dumps(value, default=_json_default)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"dataset payload is not JSON serializable: {exc}") from exc
    return dict(value)


def _first(values: Mapping[str, Any], *names: str, default: Any = None) -> Any:
    for name in names:
        if values.get(name) is not None:
            return values[name]
    return default


def _int_or_none(value: Any) -> int | None:
    return None if value is None else int(value)


def _slug(value: str) -> str:
    normalized = "".join(char if char.isalnum() or char in "-_" else "_" for char in value.strip().lower())
    return normalized or "unknown"


def _recv(stream: Any, timeout_s: float) -> Any:
    if stream is None:
        raise ConnectionError("dataset stream is not connected")
    recv = getattr(stream, "recv", None)
    if not callable(recv):
        raise TypeError("dataset stream must provide recv")
    try:
        return recv(timeout_s=timeout_s)
    except TypeError:
        return recv()


def _json_default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if hasattr(value, "value"):
        return value.value
    if hasattr(value, "__dict__"):
        return value.__dict__
    raise TypeError(f"not JSON serializable: {type(value).__name__}")
