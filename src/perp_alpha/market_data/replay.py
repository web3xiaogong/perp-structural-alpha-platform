from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Mapping

from perp_alpha.domain.enums import Venue
from perp_alpha.domain.models import MarketSnapshot
from .normalizer import MarketDataNormalizer, RawMarketEvent


@dataclass(frozen=True)
class ReplayReport:
    path: str
    records: int
    valid_records: int
    malformed_records: int
    sequence_gaps: int
    first_ts_receive: int | None
    last_ts_receive: int | None
    venues: tuple[str, ...]
    errors: tuple[str, ...] = field(default_factory=tuple)
    unknown_health_records: int = 0

    @property
    def healthy(self) -> bool:
        return self.records > 0 and self.malformed_records == 0 and self.sequence_gaps == 0 and self.unknown_health_records == 0


@dataclass(frozen=True)
class MultiVenueReplayReport:
    """Aggregate replay gate for the Lighter/Binance/Hyperliquid panel."""

    reports: tuple[ReplayReport, ...]
    expected_venues: tuple[str, ...]
    observed_venues: tuple[str, ...]
    missing_venues: tuple[str, ...]

    @property
    def healthy(self) -> bool:
        return not self.missing_venues and bool(self.reports) and all(report.healthy for report in self.reports)

    @property
    def records(self) -> int:
        return sum(report.records for report in self.reports)

    @property
    def sequence_gaps(self) -> int:
        return sum(report.sequence_gaps for report in self.reports)

    @property
    def unknown_health_records(self) -> int:
        return sum(report.unknown_health_records for report in self.reports)


class MarketReplay:
    """Replay normalized receipts without filling missing values or sequences."""

    def __init__(self, normalizer: MarketDataNormalizer | None = None) -> None:
        self.normalizer = normalizer or MarketDataNormalizer()

    def run(self, path: str | Path, on_snapshot: Callable[[MarketSnapshot], None] | None = None) -> ReplayReport:
        source = Path(path)
        records = 0
        valid = 0
        malformed = 0
        gaps = 0
        first_ts: int | None = None
        last_ts: int | None = None
        venues: set[str] = set()
        previous_sequences: dict[tuple[Venue, str | None], int] = {}
        errors: list[str] = []
        unknown_health = 0
        with source.open("r", encoding="utf-8") as handle:
            for line_no, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                records += 1
                try:
                    payload = json.loads(line)
                    raw = _raw_from_payload(payload)
                    snapshot = self.normalizer.normalize(raw)
                except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                    malformed += 1
                    errors.append(f"line={line_no}:{type(exc).__name__}:{exc}")
                    continue
                valid += 1
                venues.add(snapshot.venue.value)
                first_ts = snapshot.ts_receive if first_ts is None else min(first_ts, snapshot.ts_receive)
                last_ts = snapshot.ts_receive if last_ts is None else max(last_ts, snapshot.ts_receive)
                if snapshot.source_health.status.value != "HEALTHY":
                    unknown_health += 1
                if snapshot.sequence is not None:
                    session_id = payload.get("session_id", raw.session_id)
                    sequence_key = (snapshot.venue, str(session_id) if session_id is not None else None)
                    previous = previous_sequences.get(sequence_key)
                    continuity_ok = (
                        previous == raw.previous_sequence
                        if raw.previous_sequence is not None and previous is not None
                        else previous is None or snapshot.sequence == previous + 1
                    )
                    if not continuity_ok:
                        gaps += 1
                    previous_sequences[sequence_key] = snapshot.sequence
                if on_snapshot is not None:
                    on_snapshot(snapshot)
        return ReplayReport(str(source), records, valid, malformed, gaps, first_ts, last_ts, tuple(sorted(venues)), tuple(errors), unknown_health)

    def run_many(
        self,
        paths: Iterable[str | Path] | Mapping[str, str | Path],
        expected_venues: Iterable[Venue | str] = (Venue.LIGHTER, Venue.BINANCE, Venue.HYPERLIQUID),
        on_snapshot: Callable[[MarketSnapshot], None] | None = None,
    ) -> MultiVenueReplayReport:
        """Replay several venue files and apply one fail-closed panel gate."""

        path_values = paths.values() if isinstance(paths, Mapping) else paths
        reports = tuple(self.run(path, on_snapshot=on_snapshot) for path in path_values)
        observed = sorted({venue for report in reports for venue in report.venues})
        expected = tuple(sorted(str(venue.value if isinstance(venue, Venue) else venue) for venue in expected_venues))
        missing = tuple(venue for venue in expected if venue not in observed)
        return MultiVenueReplayReport(reports, expected, tuple(observed), missing)

    # More explicit spelling for callers building a replay-health pipeline.
    replay_health = run_many


def _raw_from_payload(payload: dict) -> RawMarketEvent:
    raw = payload.get("raw")
    if raw is None:
        snapshot = payload["snapshot"]
        raw = snapshot
    return RawMarketEvent(
        venue=Venue(str(raw["venue"])),
        symbol=str(raw.get("symbol", raw.get("canonical_symbol", "BTC-PERP"))),
        ts_exchange=_optional_int(raw.get("ts_exchange")),
        ts_receive=int(raw["ts_receive"]),
        sequence=_optional_int(raw.get("sequence")),
        bid=_optional_float(raw.get("bid")),
        ask=_optional_float(raw.get("ask")),
        bid_qty=_optional_float(raw.get("bid_qty")),
        ask_qty=_optional_float(raw.get("ask_qty")),
        mark=_optional_float(raw.get("mark")),
        index=_optional_float(raw.get("index")),
        funding_rate=_optional_float(raw.get("funding_rate")),
        funding_interval_s=_optional_int(raw.get("funding_interval_s")),
        next_funding_ts=_optional_int(raw.get("next_funding_ts")),
        open_interest=_optional_float(raw.get("open_interest")),
        session_id=(str(raw["session_id"]) if raw.get("session_id") is not None else (str(payload["session_id"]) if payload.get("session_id") is not None else None)),
        previous_sequence=_optional_int(raw.get("previous_sequence", payload.get("previous_sequence"))),
    )


def _optional_float(value) -> float | None:
    return None if value is None else float(value)


def _optional_int(value) -> int | None:
    return None if value is None else int(value)
