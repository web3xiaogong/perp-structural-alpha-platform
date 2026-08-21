from __future__ import annotations

from dataclasses import dataclass

from perp_alpha.domain.enums import HealthStatus, Venue
from perp_alpha.domain.models import MarketSnapshot, SourceHealth
from .canonical_symbols import canonicalize
from .health import HealthTracker


@dataclass(frozen=True)
class RawMarketEvent:
    venue: Venue
    symbol: str
    ts_exchange: int | None
    ts_receive: int
    sequence: int | None
    bid: float | None
    ask: float | None
    bid_qty: float | None = None
    ask_qty: float | None = None
    mark: float | None = None
    index: float | None = None
    funding_rate: float | None = None
    funding_interval_s: int | None = None
    next_funding_ts: int | None = None
    open_interest: float | None = None
    # A stream session is part of provenance, not a synthetic sequence.  It
    # lets replay distinguish a legitimate sequence reset after reconnect
    # from an in-session gap.
    session_id: str | None = None
    # Some venues (notably Binance depth) publish a previous-update pointer
    # rather than one-integer increments.  Preserve it for venue-correct
    # continuity checks.
    previous_sequence: int | None = None


class MarketDataNormalizer:
    def __init__(self) -> None:
        self._health: dict[Venue, HealthTracker] = {}

    def normalize(self, event: RawMarketEvent) -> MarketSnapshot:
        canonical = canonicalize(event.venue, event.symbol)
        tracker = self._health.setdefault(event.venue, HealthTracker(event.venue.value))
        health = tracker.on_event(
            event.ts_exchange or event.ts_receive,
            event.ts_receive,
            event.sequence,
            event.session_id,
            event.previous_sequence,
        )
        mid = None
        micro = None
        spread = None
        if event.bid is not None and event.ask is not None:
            mid = (event.bid + event.ask) / 2.0
            if mid > 0:
                spread = (event.ask - event.bid) / mid * 10_000
            if event.bid_qty and event.ask_qty and event.bid_qty + event.ask_qty > 0:
                micro = (event.bid * event.ask_qty + event.ask * event.bid_qty) / (
                    event.bid_qty + event.ask_qty
                )
            else:
                micro = mid
        return MarketSnapshot(
            venue=event.venue,
            canonical_symbol=canonical,
            ts_exchange=event.ts_exchange,
            ts_receive=event.ts_receive,
            sequence=event.sequence,
            bid=event.bid,
            ask=event.ask,
            bid_qty=event.bid_qty,
            ask_qty=event.ask_qty,
            mid=mid,
            microprice=micro,
            mark=event.mark,
            index=event.index,
            spread_bps=spread,
            funding_rate=event.funding_rate,
            funding_interval_s=event.funding_interval_s,
            next_funding_ts=event.next_funding_ts,
            open_interest=event.open_interest,
            previous_sequence=event.previous_sequence,
            source_health=health,
            source_reason=None if health.status is HealthStatus.HEALTHY else health.reason,
        )

    def mark_disconnected(self, venue: Venue, reason: str = "stream_disconnected") -> SourceHealth:
        return self._health.setdefault(venue, HealthTracker(venue.value)).disconnected(reason)
