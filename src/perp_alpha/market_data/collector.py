from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Protocol
from urllib.request import Request, urlopen

from perp_alpha.domain.enums import HealthStatus, Venue
from perp_alpha.domain.models import MarketSnapshot, utc_now_ms
from perp_alpha.storage.manifests import SessionManifestWriter
from perp_alpha.storage.paths import StoragePaths
from .normalizer import MarketDataNormalizer, RawMarketEvent

if TYPE_CHECKING:
    from perp_alpha.adapters.nautilus_bridge import PinnedNautilusBridge


class PublicSnapshotSource(Protocol):
    venue: Venue
    symbol: str

    def fetch(self, receive_ts: int | None = None) -> RawMarketEvent: ...


class SequenceEventParser(Protocol):
    """Parse one public stream payload into a Nautilus-like event mapping."""

    venue: Venue
    symbol: str

    def parse(self, payload: Any, receive_ts: int) -> dict[str, Any]: ...


@dataclass(frozen=True)
class CollectorResult:
    source: str
    venue: Venue
    symbol: str
    status: str
    ts_receive: int
    sequence: int | None
    reason: str | None = None


class JsonHttpClient:
    """Small stdlib transport so public collection has no hidden dependency."""

    def request(self, url: str, *, method: str = "GET", payload: dict[str, Any] | None = None, timeout_s: float = 10.0) -> Any:
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request = Request(url, data=data, method=method, headers={"Accept": "application/json", "Content-Type": "application/json"})
        with urlopen(request, timeout=timeout_s) as response:  # noqa: S310 - endpoint is configured explicitly
            return json.loads(response.read().decode("utf-8"))


class BinanceBookTickerSource:
    venue = Venue.BINANCE

    def __init__(self, symbol: str = "BTCUSDT", http: JsonHttpClient | None = None, base_url: str = "https://fapi.binance.com") -> None:
        self.symbol = symbol
        self.http = http or JsonHttpClient()
        self.base_url = base_url.rstrip("/")

    def fetch(self, receive_ts: int | None = None) -> RawMarketEvent:
        receive = receive_ts or utc_now_ms()
        payload = self.http.request(f"{self.base_url}/fapi/v1/ticker/bookTicker?symbol={self.symbol}")
        return RawMarketEvent(
            venue=self.venue,
            symbol=self.symbol,
            ts_exchange=_int_or_none(payload.get("time")),
            ts_receive=receive,
            sequence=None,
            bid=_float(payload.get("bidPrice")),
            ask=_float(payload.get("askPrice")),
            bid_qty=_float(payload.get("bidQty")),
            ask_qty=_float(payload.get("askQty")),
        )


class HyperliquidL2Source:
    venue = Venue.HYPERLIQUID

    def __init__(self, symbol: str = "BTC", http: JsonHttpClient | None = None, url: str = "https://api.hyperliquid.xyz/info") -> None:
        self.symbol = symbol
        self.http = http or JsonHttpClient()
        self.url = url

    def fetch(self, receive_ts: int | None = None) -> RawMarketEvent:
        receive = receive_ts or utc_now_ms()
        payload = self.http.request(self.url, method="POST", payload={"type": "l2Book", "coin": self.symbol})
        levels = payload.get("levels", [[], []])
        bid = levels[0][0] if levels and levels[0] else {}
        ask = levels[1][0] if len(levels) > 1 and levels[1] else {}
        return RawMarketEvent(
            venue=self.venue,
            symbol=self.symbol,
            ts_exchange=_int_or_none(payload.get("time")),
            ts_receive=receive,
            sequence=None,
            bid=_float(bid.get("px")),
            ask=_float(ask.get("px")),
            bid_qty=_float(bid.get("sz")),
            ask_qty=_float(ask.get("sz")),
        )


class ConfiguredBookSource:
    """Generic public BBO source for a venue-specific endpoint or fixture."""

    def __init__(
        self,
        venue: Venue,
        symbol: str,
        fetch_payload: Callable[[], dict[str, Any]],
        field_map: dict[str, str],
    ) -> None:
        self.venue = venue
        self.symbol = symbol
        self.fetch_payload = fetch_payload
        self.field_map = field_map

    def fetch(self, receive_ts: int | None = None) -> RawMarketEvent:
        payload = self.fetch_payload()
        receive = receive_ts or utc_now_ms()
        def get(key: str) -> Any:
            return payload.get(self.field_map.get(key, key))
        return RawMarketEvent(
            venue=self.venue,
            symbol=self.symbol,
            ts_exchange=_int_or_none(get("ts_exchange")),
            ts_receive=receive,
            sequence=_int_or_none(get("sequence")),
            bid=_float(get("bid")),
            ask=_float(get("ask")),
            bid_qty=_float(get("bid_qty")),
            ask_qty=_float(get("ask_qty")),
            mark=_float(get("mark")),
            index=_float(get("index")),
            funding_rate=_float(get("funding_rate")),
            funding_interval_s=_int_or_none(get("funding_interval_s")),
            next_funding_ts=_int_or_none(get("next_funding_ts")),
            open_interest=_float(get("open_interest")),
            previous_sequence=_int_or_none(get("previous_sequence")),
        )


class BinanceDepthEventParser:
    """Normalize Binance USD-M depth events while preserving update id.

    ``u`` is the final update id for a depth event.  A websocket adapter may
    expose it as ``sequence`` already; both forms are accepted and no value
    is fabricated when the venue omits it.
    """

    venue = Venue.BINANCE

    def __init__(self, symbol: str = "BTCUSDT") -> None:
        self.symbol = symbol

    def parse(self, payload: Any, receive_ts: int) -> dict[str, Any]:
        data = payload.get("data", payload) if isinstance(payload, dict) else payload
        bids = data.get("b", data.get("bids", []))
        asks = data.get("a", data.get("asks", []))
        bid = bids[0] if bids else {}
        ask = asks[0] if asks else {}
        return {
            "venue": self.venue.value,
            "symbol": str(data.get("s", self.symbol)),
            "ts_event": _int_or_none(data.get("E", data.get("time"))),
            "ts_receive": receive_ts,
            "sequence": _int_or_none(data.get("u", data.get("sequence"))),
            "previous_sequence": _int_or_none(data.get("pu", data.get("previous_sequence"))),
            "bid": _float(_level_value(bid, 0, "price", "px")),
            "ask": _float(_level_value(ask, 0, "price", "px")),
            "bid_qty": _float(_level_value(bid, 1, "qty", "sz")),
            "ask_qty": _float(_level_value(ask, 1, "qty", "sz")),
        }


class HyperliquidL2EventParser:
    """Normalize Hyperliquid websocket l2Book payloads.

    Hyperliquid's public REST snapshot has no sequence.  This parser keeps
    ``sequence`` absent unless an event-stream payload explicitly supplies it,
    so replay health remains UNKNOWN instead of silently passing.
    """

    venue = Venue.HYPERLIQUID

    def __init__(self, symbol: str = "BTC") -> None:
        self.symbol = symbol

    def parse(self, payload: Any, receive_ts: int) -> dict[str, Any]:
        data = payload.get("data", payload) if isinstance(payload, dict) else payload
        levels = data.get("levels", [[], []])
        bids = levels[0] if levels else []
        asks = levels[1] if len(levels) > 1 else []
        bid = bids[0] if bids else {}
        ask = asks[0] if asks else {}
        return {
            "venue": self.venue.value,
            "symbol": str(data.get("coin", self.symbol)),
            "ts_event": _int_or_none(data.get("time", data.get("ts_event"))),
            "ts_receive": receive_ts,
            "sequence": _int_or_none(data.get("sequence", data.get("seq"))),
            "bid": _float(_level_value(bid, 0, "px", "price")),
            "ask": _float(_level_value(ask, 0, "px", "price")),
            "bid_qty": _float(_level_value(bid, 1, "sz", "qty")),
            "ask_qty": _float(_level_value(ask, 1, "sz", "qty")),
        }


class LighterBookEventParser:
    """Normalize Lighter book events from the pinned Nautilus adapter."""

    venue = Venue.LIGHTER

    def __init__(self, symbol: str = "BTC-PERP") -> None:
        self.symbol = symbol

    def parse(self, payload: Any, receive_ts: int) -> dict[str, Any]:
        data = payload.get("data", payload) if isinstance(payload, dict) else payload
        return {
            "venue": self.venue.value,
            "symbol": str(_read_any(data, "instrument_id", _read_any(data, "symbol", self.symbol))),
            "ts_event": _int_or_none(_read_any(data, "ts_event", _read_any(data, "timestamp", None))),
            "ts_receive": receive_ts,
            "sequence": _int_or_none(_read_any(data, "sequence", _read_any(data, "seq", None))),
            "bid": _float(_read_any(data, "bid", _read_any(data, "bid_price", None))),
            "ask": _float(_read_any(data, "ask", _read_any(data, "ask_price", None))),
            "bid_qty": _float(_read_any(data, "bid_qty", _read_any(data, "bid_size", None))),
            "ask_qty": _float(_read_any(data, "ask_qty", _read_any(data, "ask_size", None))),
        }


class NautilusSequenceStreamSource:
    """One-event source backed by an injected sequence-bearing stream.

    On a receive error the current stream is closed and a new session is
    created.  The error is surfaced to ``PublicMarketCollector`` so health
    records contain a disconnect; the next collection iteration reconnects.
    """

    def __init__(
        self,
        bridge: "PinnedNautilusBridge",
        parser: SequenceEventParser,
        stream_factory: Callable[[], Any],
        timeout_s: float = 10.0,
    ) -> None:
        self.bridge = bridge
        self.parser = parser
        self.venue = parser.venue
        self.symbol = parser.symbol
        self.stream_factory = stream_factory
        self.timeout_s = timeout_s
        self._stream: Any | None = None
        self._session_counter = 0
        self.session_id: str | None = None

    def fetch(self, receive_ts: int | None = None) -> RawMarketEvent:
        receive = receive_ts or utc_now_ms()
        self._ensure_connected()
        try:
            payload = _stream_recv(self._stream, self.timeout_s)
            if payload is None:
                raise ConnectionError("public stream returned no event")
            event = self.parser.parse(payload, receive)
            raw = self.bridge.raw_market_event(event)
            return RawMarketEvent(
                venue=raw.venue,
                symbol=raw.symbol,
                ts_exchange=raw.ts_exchange,
                ts_receive=raw.ts_receive,
                sequence=raw.sequence,
                bid=raw.bid,
                ask=raw.ask,
                bid_qty=raw.bid_qty,
                ask_qty=raw.ask_qty,
                mark=raw.mark,
                index=raw.index,
                funding_rate=raw.funding_rate,
                funding_interval_s=raw.funding_interval_s,
                next_funding_ts=raw.next_funding_ts,
                open_interest=raw.open_interest,
                session_id=self.session_id,
                previous_sequence=raw.previous_sequence,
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
        self.session_id = f"{self.venue.value}-stream-{self._session_counter}-{utc_now_ms()}"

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


# Explicit alias used by callers that emphasize the sequence-bearing gate.
NautilusSequenceBearingSource = NautilusSequenceStreamSource


class NautilusSnapshotSource:
    """Adapt a pinned Nautilus public event provider into collector receipts."""

    def __init__(self, bridge: "PinnedNautilusBridge", symbol: str, event_provider: Callable[[], Any]) -> None:
        self.bridge = bridge
        self.venue = bridge.venue
        self.symbol = symbol
        self.event_provider = event_provider

    def fetch(self, receive_ts: int | None = None) -> RawMarketEvent:
        snapshot = self.bridge.market_snapshot(self.event_provider())
        return RawMarketEvent(
            venue=snapshot.venue,
            symbol=self.symbol,
            ts_exchange=snapshot.ts_exchange,
            ts_receive=receive_ts or snapshot.ts_receive,
            sequence=snapshot.sequence,
            bid=snapshot.bid,
            ask=snapshot.ask,
            bid_qty=snapshot.bid_qty,
            ask_qty=snapshot.ask_qty,
            mark=snapshot.mark,
            index=snapshot.index,
            funding_rate=snapshot.funding_rate,
            funding_interval_s=snapshot.funding_interval_s,
            next_funding_ts=snapshot.next_funding_ts,
            open_interest=snapshot.open_interest,
            previous_sequence=snapshot.previous_sequence,
        )


class PublicMarketCollector:
    """Append-only public receipt collector with explicit health manifests."""

    def __init__(self, root: str | Path, sources: list[PublicSnapshotSource], normalizer: MarketDataNormalizer | None = None) -> None:
        self.paths = StoragePaths.resolve(root)
        self.paths.ensure()
        self.sources = sources
        self.normalizer = normalizer or MarketDataNormalizer()
        self.started_at = utc_now_ms()
        self.session_id = f"collector-{self.started_at}"
        self.counts: dict[str, int] = {source.venue.value: 0 for source in sources}
        self.failures: dict[str, int] = {source.venue.value: 0 for source in sources}

    def collect_once(self, now_ms: int | None = None) -> list[CollectorResult]:
        receive_ts = now_ms or utc_now_ms()
        results: list[CollectorResult] = []
        for source in self.sources:
            key = source.venue.value
            try:
                raw = source.fetch(receive_ts)
                snapshot = self.normalizer.normalize(raw)
                self._write_receipts(raw, snapshot)
                self.counts[key] += 1
                result = CollectorResult(source.__class__.__name__, source.venue, snapshot.canonical_symbol, snapshot.source_health.status.value, snapshot.ts_receive, snapshot.sequence, snapshot.source_reason)
            except Exception as exc:  # collector must report failure and continue other sources
                self.failures[key] += 1
                health = self.normalizer.mark_disconnected(source.venue, f"collector_error:{type(exc).__name__}")
                self._write_health(source.venue, source.symbol, health, receive_ts, str(exc), getattr(source, "session_id", self.session_id))
                result = CollectorResult(source.__class__.__name__, source.venue, source.symbol, health.status.value, receive_ts, None, str(exc))
            results.append(result)
        return results

    def run(self, iterations: int = 1, interval_s: float = 0.0) -> dict[str, Any]:
        if iterations <= 0:
            raise ValueError("iterations must be positive; use a supervisor for unbounded collection")
        all_results: list[CollectorResult] = []
        for index in range(iterations):
            all_results.extend(self.collect_once())
            if index + 1 < iterations and interval_s > 0:
                time.sleep(interval_s)
        finished = utc_now_ms()
        manifest = {
            "schema": "perp-alpha-collector-manifest-v1",
            "session_id": self.session_id,
            "started_at": self.started_at,
            "finished_at": finished,
            "resolved_data_root": str(self.paths.root),
            "sources": [source.__class__.__name__ for source in self.sources],
            "counts": self.counts,
            "failures": self.failures,
            "results": [asdict(result) for result in all_results],
            "health_ready": all(result.status == HealthStatus.HEALTHY.value for result in all_results) and not any(self.failures.values()),
            "research_only": True,
            "orders_submitted": False,
        }
        path = self.paths.health / "manifests" / f"collector-{self.started_at}.json"
        SessionManifestWriter(path).write(manifest)
        return manifest

    def _write_receipts(self, raw: RawMarketEvent, snapshot: MarketSnapshot) -> None:
        date = datetime.fromtimestamp(snapshot.ts_receive / 1000, tz=timezone.utc).date().isoformat()
        bronze = self.paths.bronze / raw.venue.value / "bbo" / f"date={date}" / "receipts.jsonl"
        normalized = self.paths.normalized / raw.venue.value / "bbo" / f"date={date}" / "snapshots.jsonl"
        session_id = raw.session_id or self.session_id
        self._append(bronze, {"schema": "perp-alpha-raw-market-v1", "session_id": session_id, "raw": asdict(raw), "captured_at": snapshot.ts_receive})
        self._append(normalized, {"schema": "perp-alpha-market-snapshot-v1", "session_id": session_id, "snapshot": asdict(snapshot)})
        self._write_health(raw.venue, snapshot.canonical_symbol, snapshot.source_health, snapshot.ts_receive, snapshot.source_reason, session_id)

    def _write_health(self, venue: Venue, symbol: str, health: Any, ts_receive: int, reason: str | None, session_id: str | None = None) -> None:
        date = datetime.fromtimestamp(ts_receive / 1000, tz=timezone.utc).date().isoformat()
        path = self.paths.health / "coverage" / venue.value / f"date={date}" / "events.jsonl"
        self._append(path, {"schema": "perp-alpha-health-v1", "venue": venue.value, "symbol": symbol, "session_id": session_id, "ts_receive": ts_receive, "status": health.status.value if isinstance(health.status, HealthStatus) else str(health.status), "gap_count": health.gap_count, "disconnect_count": health.disconnect_count, "reason": reason or health.reason})

    @staticmethod
    def _append(path: Path, payload: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, sort_keys=True, default=_json_default) + "\n")


def _json_default(value: Any) -> Any:
    if hasattr(value, "value"):
        return value.value
    if hasattr(value, "__dict__"):
        return value.__dict__
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def _float(value: Any) -> float | None:
    return None if value is None else float(value)


def _int_or_none(value: Any) -> int | None:
    return None if value is None else int(value)


def _level_value(level: Any, index: int, *keys: str) -> Any:
    if isinstance(level, (list, tuple)):
        return level[index] if len(level) > index else None
    if isinstance(level, dict):
        for key in keys:
            if key in level:
                return level[key]
    return None


def _read_any(value: Any, name: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(name, default)
    return getattr(value, name, default)


def _stream_recv(stream: Any, timeout_s: float) -> Any:
    if stream is None:
        raise ConnectionError("public stream is not connected")
    recv = getattr(stream, "recv", None)
    if not callable(recv):
        raise TypeError("injected public stream must provide recv")
    try:
        return recv(timeout_s=timeout_s)
    except TypeError:
        # Test doubles and Nautilus wrappers may expose recv() without a
        # keyword timeout; accepting that shape does not alter health rules.
        return recv()
