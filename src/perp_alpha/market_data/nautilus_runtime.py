from __future__ import annotations

import importlib
import importlib.metadata
import threading
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Iterable

from perp_alpha.domain.enums import Venue
from perp_alpha.domain.models import utc_now_ms
from perp_alpha.market_data.continuous import (
    ContinuousResearchCollector,
    DatasetObservation,
    GenericNautilusDatasetParser,
)


@dataclass(frozen=True)
class NautilusVenueSpec:
    venue: Venue
    client_name: str
    instrument_id: str
    symbol: str = "BTC-PERP"


DEFAULT_NAUTILUS_SPECS = (
    NautilusVenueSpec(Venue.LIGHTER, "LIGHTER", "BTC-PERP.LIGHTER"),
    NautilusVenueSpec(Venue.BINANCE, "BINANCE", "BTCUSDT-PERP.BINANCE"),
    NautilusVenueSpec(Venue.HYPERLIQUID, "HYPERLIQUID", "BTC-USD-PERP.HYPERLIQUID"),
)
CONTINUOUS_DATASETS = ("bbo", "l2", "trades", "mark_index", "funding", "open_interest", "fees", "instrument_metadata")


def inspect_nautilus_runtime() -> dict[str, Any]:
    """Report whether the pinned Python runtime and all three adapters import."""

    modules = {
        "core": "nautilus_trader.live",
        "lighter": "nautilus_trader.adapters.lighter",
        "binance": "nautilus_trader.adapters.binance",
        "hyperliquid": "nautilus_trader.adapters.hyperliquid",
    }
    loaded: dict[str, bool] = {}
    errors: dict[str, str] = {}
    for name, module_name in modules.items():
        try:
            importlib.import_module(module_name)
            loaded[name] = True
        except Exception as exc:
            loaded[name] = False
            errors[name] = f"{type(exc).__name__}:{exc}"
    factories = {}
    for name, module_name in {"lighter": modules["lighter"], "binance": modules["binance"], "hyperliquid": modules["hyperliquid"]}.items():
        if not loaded.get(name):
            factories[name] = False
            continue
        module = importlib.import_module(module_name)
        factories[name] = any(hasattr(module, candidate) for candidate in (f"{name.title()}LiveDataClientFactory", f"{name.title()}DataClientFactory"))
    loaded["factories"] = all(factories.values())
    if not loaded["factories"]:
        errors["factories"] = f"missing:{[name for name, ok in factories.items() if not ok]}"
    try:
        version = importlib.metadata.version("nautilus-trader")
    except importlib.metadata.PackageNotFoundError:
        version = None
    return {"status": "PASS" if all(loaded.values()) else "BLOCKED", "version": version, "loaded": loaded, "factories": factories, "errors": errors}


class NautilusContinuousRuntime:
    """Run public-only pinned Nautilus clients into the continuous writer."""

    def __init__(
        self,
        root: str | Path,
        *,
        window_s: float = 60.0,
        slug: str = "perp_structural_alpha",
        specs: Iterable[NautilusVenueSpec] = DEFAULT_NAUTILUS_SPECS,
        expected_datasets: tuple[str, ...] = CONTINUOUS_DATASETS,
    ) -> None:
        if window_s <= 0:
            raise ValueError("window_s must be positive")
        self.root = root
        self.window_s = window_s
        self.slug = slug
        self.specs = tuple(specs)
        self.expected_datasets = expected_datasets

    def run(self) -> dict[str, Any]:
        self._require_runtime()
        collector = ContinuousResearchCollector(
            self.root,
            [_NativeDatasetDescriptor(spec, dataset) for spec in self.specs for dataset in self.expected_datasets],
            slug=self.slug,
            expected_datasets=self.expected_datasets,
        )
        node = self._build_node(collector)
        # ``LiveNode.stop`` borrows the Rust node and is thread-affine.  The
        # public handle is explicitly thread-safe and is the supported way to
        # bound a hosted run from a timer/supervisor thread.
        timer = threading.Timer(self.window_s, node.handle().stop)
        timer.daemon = True
        timer.start()
        try:
            node.run()
        finally:
            timer.cancel()
            node.dispose()
        return collector.finalize(
            {
                "runtime": "nautilus_live_public_data",
                "window_s": self.window_s,
                "nautilus_runtime": inspect_nautilus_runtime(),
            }
        )

    @staticmethod
    def _require_runtime() -> None:
        status = inspect_nautilus_runtime()
        if status["status"] != "PASS":
            raise RuntimeError(f"pinned Nautilus runtime unavailable: {status['errors']}")

    def _build_node(self, collector: ContinuousResearchCollector) -> Any:
        live = importlib.import_module("nautilus_trader.live")
        common = importlib.import_module("nautilus_trader.common")
        model = importlib.import_module("nautilus_trader.model")
        trading = importlib.import_module("nautilus_trader.trading")
        binance = importlib.import_module("nautilus_trader.adapters.binance")
        hyperliquid = importlib.import_module("nautilus_trader.adapters.hyperliquid")
        lighter = importlib.import_module("nautilus_trader.adapters.lighter")

        trader_id = model.TraderId.from_str("PERP-ALPHA-DATA-001")
        builder = live.LiveNode.builder("PERP-ALPHA-PUBLIC-DATA", trader_id, common.Environment.LIVE)
        provider = getattr(binance, "BinanceInstrumentProviderConfig")
        builder.add_data_client(
            "BINANCE",
            _factory(binance, "BinanceLiveDataClientFactory", "BinanceDataClientFactory"),
            binance.BinanceDataClientConfig(
                product_type=binance.BinanceProductType.USD_M,
                environment=binance.BinanceEnvironment.LIVE,
                instrument_provider=provider(load_ids=[spec.instrument_id for spec in self.specs if spec.venue is Venue.BINANCE]),
            ),
        )
        builder.add_data_client(
            "HYPERLIQUID",
            _factory(hyperliquid, "HyperliquidLiveDataClientFactory", "HyperliquidDataClientFactory"),
            hyperliquid.HyperliquidDataClientConfig(environment=hyperliquid.HyperliquidEnvironment.MAINNET),
        )
        builder.add_data_client(
            "LIGHTER",
            _factory(lighter, "LighterLiveDataClientFactory", "LighterDataClientFactory"),
            lighter.LighterDataClientConfig(environment=lighter.LighterEnvironment.MAINNET),
        )
        engine_config = live.LiveDataEngineConfig(validate_data_sequence=True, buffer_deltas=True)
        builder.with_data_engine_config(engine_config)
        node = builder.build()
        node.add_strategy(_NautilusCollectorStrategy(collector, self.specs, trading.Strategy, model))
        return node


class _NativeDatasetDescriptor:
    def __init__(self, spec: NautilusVenueSpec, dataset: str) -> None:
        self.venue, self.dataset, self.symbol = spec.venue, dataset, spec.symbol

    def fetch(self, receive_ts: int | None = None) -> DatasetObservation:
        raise RuntimeError("native descriptor is callback-fed; fetch is not available")


def _NautilusCollectorStrategy(collector: ContinuousResearchCollector, specs: tuple[NautilusVenueSpec, ...], Strategy: Any, model: Any) -> Any:
    class CollectorStrategy(Strategy):
        def __init__(self) -> None:
            super().__init__()
            self._collector = collector
            self._spec_by_venue = {spec.client_name: spec for spec in specs}
            self._model = model

        def on_start(self) -> None:
            book_type = self._model.BookType.L2_MBP
            for spec in specs:
                instrument_id = self._model.InstrumentId.from_str(spec.instrument_id)
                client_id = self._model.ClientId.from_str(spec.client_name)
                self.subscribe_instrument(instrument_id, client_id=client_id)
                self.subscribe_book_deltas(instrument_id, book_type=book_type, depth=100, client_id=client_id, managed=True)
                self.subscribe_quotes(instrument_id, client_id=client_id)
                self.subscribe_trades(instrument_id, client_id=client_id)
                self.subscribe_mark_prices(instrument_id, client_id=client_id)
                self.subscribe_index_prices(instrument_id, client_id=client_id)
                self.subscribe_funding_rates(instrument_id, client_id=client_id)

        def on_quote(self, event: Any) -> None:
            self._emit("bbo", event, sequence_required=False)

        def on_book_deltas(self, event: Any) -> None:
            self._emit("l2", event, sequence_required=True)

        def on_trade(self, event: Any) -> None:
            self._emit("trades", event, sequence_required=False)

        def on_mark_price(self, event: Any) -> None:
            self._emit("mark_index", event, sequence_required=False)

        def on_index_price(self, event: Any) -> None:
            self._emit("mark_index", event, sequence_required=False)

        def on_funding_rate(self, event: Any) -> None:
            self._emit("funding", event, sequence_required=False)

        def on_instrument(self, event: Any) -> None:
            self._emit("instrument_metadata", event, sequence_required=False)
            self._emit("fees", event, sequence_required=False)

        def on_data(self, event: Any) -> None:
            if "openinterest" in type(event).__name__.lower():
                self._emit("open_interest", event, sequence_required=False)

        def _emit(self, dataset: str, event: Any, sequence_required: bool) -> None:
            values = event.to_dict() if callable(getattr(event, "to_dict", None)) else _event_mapping(event)
            instrument = str(values.get("instrument_id", values.get("id", "")))
            client_name = instrument.rsplit(".", 1)[-1]
            spec = self._spec_by_venue.get(client_name)
            if spec is None:
                return
            parser = GenericNautilusDatasetParser(dataset, spec.venue, spec.symbol, sequence_required=sequence_required)
            observation = parser.parse(values, utc_now_ms())
            self._collector.ingest(replace(observation, session_id=self._collector.session_id))

    return CollectorStrategy()


def _event_mapping(event: Any) -> dict[str, Any]:
    if hasattr(event, "__dict__"):
        return dict(vars(event))
    # OrderBookDeltas is a Rust extension type without ``to_dict`` or a
    # Python ``__dict__``.  Keep its sequence-bearing envelope and serialize
    # each delta through the richer OrderBookDelta representation.
    if type(event).__name__ == "OrderBookDeltas":
        values: dict[str, Any] = {}
        for name in ("instrument_id", "sequence", "ts_event", "ts_init", "flags"):
            value = getattr(event, name, None)
            if value is not None:
                values[name] = value
        deltas = getattr(event, "deltas", ())
        values["deltas"] = [
            item.to_dict() if callable(getattr(item, "to_dict", None)) else _event_mapping(item)
            for item in deltas
        ]
        return values
    # Other Rust event types generally expose a stable field list through
    # ``get_fields`` even when ``to_dict`` is intentionally absent.
    get_fields = getattr(event, "get_fields", None)
    if callable(get_fields):
        return {name: getattr(event, name) for name in get_fields() if hasattr(event, name)}
    raise TypeError(f"Nautilus event does not expose to_dict: {type(event).__name__}")


def _factory(module: Any, *names: str) -> Any:
    for name in names:
        factory = getattr(module, name, None)
        if factory is not None:
            return factory()
    raise RuntimeError(f"Nautilus adapter has no data client factory: {names}")
