from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from perp_alpha.domain.enums import ExecutionStatus, Venue
from perp_alpha.domain.models import MarketSnapshot, OrderIntent
from perp_alpha.execution.adapter import VenueOrder
from perp_alpha.market_data.normalizer import MarketDataNormalizer, RawMarketEvent


NAUTILUS_REPOSITORY = "https://github.com/nautechsystems/nautilus_trader"
NAUTILUS_PINNED_COMMIT = "2114cf6f761429e0adb5ca9596fcd7b895b16011"


class NautilusClient(Protocol):
    """Minimal client surface required from a pinned Nautilus adapter."""

    def submit_order(self, intent: OrderIntent) -> Any: ...

    def query_order(self, client_order_id: str) -> Any: ...


class NautilusPublicEventStream(Protocol):
    """Minimal injected surface for a pinned Nautilus public data stream.

    The concrete websocket lifecycle stays in the pinned Nautilus adapter. A
    small protocol keeps this repository deterministic and credential-free
    while still exercising reconnect and sequence contracts.
    """

    def connect(self) -> Any: ...

    def recv(self, timeout_s: float | None = None) -> Any: ...

    def close(self) -> Any: ...


@dataclass(frozen=True)
class NautilusReferenceStatus:
    path: str
    expected_commit: str
    actual_commit: str | None
    matches: bool
    reason: str


def inspect_pinned_reference(path: str | Path) -> NautilusReferenceStatus:
    """Verify the local reference clone without importing or executing it."""

    ref = Path(path)
    if not (ref / ".git").exists():
        return NautilusReferenceStatus(str(ref), NAUTILUS_PINNED_COMMIT, None, False, "git_directory_missing")
    try:
        result = subprocess.run(
            ["git", "-C", str(ref), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return NautilusReferenceStatus(str(ref), NAUTILUS_PINNED_COMMIT, None, False, f"git_probe_failed:{exc}")
    actual = result.stdout.strip()
    matches = actual == NAUTILUS_PINNED_COMMIT
    return NautilusReferenceStatus(
        str(ref), NAUTILUS_PINNED_COMMIT, actual, matches, "pinned" if matches else "commit_mismatch"
    )


class NautilusBridge(Protocol):
    """Pinned adapter seam; venue-specific clients stay outside the strategy."""

    def market_snapshot(self, event: Any) -> MarketSnapshot: ...

    def submit(self, intent: OrderIntent) -> Any: ...

    def query(self, client_order_id: str) -> Any: ...


class PinnedNautilusBridge:
    """Translate pinned Nautilus events/reports into project contracts.

    The bridge deliberately accepts injected clients. This keeps credentials,
    signing, and network lifecycle inside Nautilus while making the translation
    and safety boundary testable without a live account.
    """

    def __init__(
        self,
        venue: Venue,
        normalizer: MarketDataNormalizer | None = None,
        client: NautilusClient | None = None,
        allow_submit: bool = False,
    ) -> None:
        self.venue = venue
        self.normalizer = normalizer or MarketDataNormalizer()
        self.client = client
        self.allow_submit = allow_submit

    def market_snapshot(self, event: Any) -> MarketSnapshot:
        raw = self.raw_market_event(event)
        return self.normalizer.normalize(raw)

    def raw_market_event(self, event: Any) -> RawMarketEvent:
        """Expose the normalized raw contract for sequence-bearing streams."""

        return self._raw_event(event)

    def submit(self, intent: OrderIntent) -> Any:
        if not self.allow_submit:
            raise PermissionError("Nautilus bridge submit is disabled; arm testnet or controlled-live explicitly")
        if self.client is None:
            raise RuntimeError("Nautilus client is not injected")
        return self.client.submit_order(intent)

    def query(self, client_order_id: str) -> Any:
        if self.client is None:
            raise RuntimeError("Nautilus client is not injected")
        return self.client.query_order(client_order_id)

    def as_venue_order(self, response: Any, client_order_id: str) -> VenueOrder:
        """Map a Nautilus order report or test double to the local order contract."""

        status = _read(response, "status", "UNKNOWN")
        status_value = getattr(status, "value", status)
        try:
            mapped_status = ExecutionStatus(str(status_value).upper())
        except ValueError:
            mapped_status = ExecutionStatus.UNKNOWN
        order_id = _read(response, "order_id", _read(response, "venue_order_id", None))
        if order_id is None:
            order_id = _read(response, "client_order_id", client_order_id)
        return VenueOrder(
            order_id=str(order_id),
            client_order_id=client_order_id,
            status=mapped_status,
            filled_qty=float(_read(response, "filled_qty", _read(response, "quantity", 0.0)) or 0.0),
            avg_price=_float_or_none(_read(response, "avg_price", _read(response, "price", None))),
            venue_trade_id=_string_or_none(_read(response, "venue_trade_id", _read(response, "trade_id", None))),
            reason=_string_or_none(_read(response, "reason", _read(response, "message", None))),
        )

    def _raw_event(self, event: Any) -> RawMarketEvent:
        return RawMarketEvent(
            venue=self.venue,
            symbol=str(_read(event, "symbol", _read(event, "instrument_id", "BTC-PERP"))),
            ts_exchange=_int_or_none(_read(event, "ts_exchange", _read(event, "ts_event", None))),
            ts_receive=int(_read(event, "ts_receive", _read(event, "ts_init", 0))),
            sequence=_int_or_none(_read(event, "sequence", _read(event, "seq", None))),
            bid=_float_or_none(_read(event, "bid", _read(event, "bid_price", None))),
            ask=_float_or_none(_read(event, "ask", _read(event, "ask_price", None))),
            bid_qty=_float_or_none(_read(event, "bid_qty", _read(event, "bid_size", None))),
            ask_qty=_float_or_none(_read(event, "ask_qty", _read(event, "ask_size", None))),
            mark=_float_or_none(_read(event, "mark", _read(event, "mark_price", None))),
            index=_float_or_none(_read(event, "index", _read(event, "index_price", None))),
            funding_rate=_float_or_none(_read(event, "funding_rate", None)),
            funding_interval_s=_int_or_none(_read(event, "funding_interval_s", None)),
            next_funding_ts=_int_or_none(_read(event, "next_funding_ts", None)),
            open_interest=_float_or_none(_read(event, "open_interest", None)),
            previous_sequence=_int_or_none(_read(event, "previous_sequence", _read(event, "prev_sequence", _read(event, "pu", None)))),
        )


class NautilusExecutionAdapter:
    """ExecutionAdapter implementation over a pinned Nautilus bridge."""

    def __init__(self, bridge: PinnedNautilusBridge) -> None:
        self.bridge = bridge
        self.venue = bridge.venue

    def submit(self, intent: OrderIntent) -> VenueOrder:
        response = self.bridge.submit(intent)
        return self.bridge.as_venue_order(response, intent.client_order_id)

    def query(self, client_order_id: str) -> VenueOrder | None:
        response = self.bridge.query(client_order_id)
        if response is None:
            return None
        return self.bridge.as_venue_order(response, client_order_id)


def _read(value: Any, name: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(name, default)
    return getattr(value, name, default)


def _float_or_none(value: Any) -> float | None:
    return None if value is None else float(value)


def _int_or_none(value: Any) -> int | None:
    return None if value is None else int(value)


def _string_or_none(value: Any) -> str | None:
    return None if value is None else str(value)
