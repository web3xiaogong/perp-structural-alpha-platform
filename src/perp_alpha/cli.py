from __future__ import annotations

import argparse
import json

from perp_alpha.admission import AdmissionFramework
from perp_alpha.adapters.nautilus_bridge import inspect_pinned_reference
from perp_alpha.config.loader import load_config, validate_config
from perp_alpha.domain.enums import AdmissionStage, RuntimeMode, Venue
from perp_alpha.domain.models import utc_now_ms
from perp_alpha.execution.canary import ControlledLiveCanary
from perp_alpha.execution.coordinator import ExecutionCoordinator
from perp_alpha.execution.paper import PaperExecutionAdapter
from perp_alpha.fair.engine import CompositeFairEngine, FairEngineConfig
from perp_alpha.features.engine import FeatureEngine
from perp_alpha.ledger.repository import LedgerRepository
from perp_alpha.market_data.collector import BinanceBookTickerSource, HyperliquidL2Source, PublicMarketCollector, PublicSnapshotSource
from perp_alpha.market_data.normalizer import MarketDataNormalizer, RawMarketEvent
from perp_alpha.market_data.replay import MarketReplay
from perp_alpha.market_data.continuous import ContinuousResearchCollector, DatasetObservation
from perp_alpha.market_data.nautilus_runtime import NautilusContinuousRuntime, inspect_nautilus_runtime
from perp_alpha.market_data.windowed import collect_nautilus_windows, replay_to_dict, verify_continuous_retention
from perp_alpha.risk.gate import RiskGate, RiskLimits
from perp_alpha.runtime.paper import PaperRuntime
from perp_alpha.runtime.shadow import ShadowRuntime
from perp_alpha.strategy.maker.policy import OneSidedMakerPolicy, QuotePolicyConfig


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="perp-alpha")
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate-config")
    validate.add_argument("--config", default="configs/phase1.example.yaml")
    shadow = sub.add_parser("run-shadow")
    shadow.add_argument("--config", default="configs/phase1.example.yaml")
    collect = sub.add_parser("collect-public")
    collect.add_argument("--config", default="configs/phase1.example.yaml")
    collect.add_argument("--iterations", type=int, default=1)
    collect.add_argument("--interval-s", type=float, default=0.0)
    collect.add_argument("--fixture", action="store_true", help="use deterministic fixture sources; no network")
    continuous = sub.add_parser("collect-continuous")
    continuous.add_argument("--config", default="configs/phase1.example.yaml")
    continuous.add_argument("--iterations", type=int, default=1)
    continuous.add_argument("--interval-s", type=float, default=0.0)
    continuous.add_argument("--fixture", action="store_true", help="write deterministic multi-dataset fixture only")
    sub.add_parser("nautilus-runtime-status")
    collect_nautilus = sub.add_parser("collect-nautilus")
    collect_nautilus.add_argument("--config", default="configs/phase1.example.yaml")
    collect_nautilus.add_argument("--window-s", type=float, default=60.0)
    collect_nautilus.add_argument("--slug", default="perp_structural_alpha")
    collect_windows = sub.add_parser("collect-nautilus-windows")
    collect_windows.add_argument("--config", default="configs/phase1.example.yaml")
    collect_windows.add_argument("--window-s", type=float, default=10.0)
    collect_windows.add_argument("--windows", type=int, default=3)
    collect_windows.add_argument("--interval-s", type=float, default=0.0)
    collect_windows.add_argument("--slug", default="perp_structural_alpha_native_windows")
    verify_continuous = sub.add_parser("verify-continuous")
    verify_continuous.add_argument("--config", default="configs/phase1.example.yaml")
    verify_continuous.add_argument("--slug", required=True)
    replay = sub.add_parser("replay-health")
    replay.add_argument("--path", required=True, nargs="+")
    replay.add_argument("--expected-venue", action="append", dest="expected_venues", choices=[venue.value for venue in Venue], default=None)
    paper = sub.add_parser("run-paper")
    paper.add_argument("--config", default="configs/paper.example.yaml")
    nautilus = sub.add_parser("nautilus-status")
    nautilus.add_argument("--reference", default=r"%USERPROFILE%\Documents\ChatGPT\_references\nautilus_trader")
    canary = sub.add_parser("canary-status")
    canary.add_argument("--config", default="configs/phase1.example.yaml")
    canary.add_argument("--reference", default=r"%USERPROFILE%\Documents\ChatGPT\_references\nautilus_trader")
    canary.add_argument("--adapter-ready", action="store_true")
    canary.add_argument("--reconciliation-ready", action="store_true")
    canary.add_argument("--source-health-ok", action="store_true")
    canary.add_argument("--breaker-clear", action="store_true")
    inspect = sub.add_parser("inspect-ledger")
    inspect.add_argument("--ledger", default=None)
    sub.add_parser("admission-status")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "validate-config":
        try:
            config = load_config(args.config)
            errors = validate_config(config)
        except Exception as exc:
            print(json.dumps({"status": "BLOCKED", "error": str(exc)}))
            return 1
        print(json.dumps({"status": "PASS" if not errors else "BLOCKED", "errors": errors, "runtime_mode": config.runtime_mode.value, "live_execution": config.live_execution_enabled}, indent=2))
        return 0 if not errors else 1
    if args.command == "inspect-ledger":
        if args.ledger is None:
            config = load_config("configs/phase1.example.yaml")
            ledger_path = config.ledger_path
        else:
            ledger_path = args.ledger
        ledger = LedgerRepository(ledger_path)
        print(json.dumps(ledger.replay_state(), indent=2, default=str))
        ledger.close()
        return 0
    if args.command == "admission-status":
        framework = AdmissionFramework()
        gate_result = framework.evaluate(AdmissionStage.RESEARCH_ONLY, {"code_contracts": True}, 0)
        print(json.dumps({"stage": gate_result.stage.value, "status": gate_result.reason, "live_execution": False}, indent=2))
        return 0
    if args.command == "nautilus-status":
        status = inspect_pinned_reference(args.reference)
        print(json.dumps({"repository": "https://github.com/nautechsystems/nautilus_trader", "path": status.path, "expected_commit": status.expected_commit, "actual_commit": status.actual_commit, "matches": status.matches, "reason": status.reason}, indent=2))
        return 0 if status.matches else 1
    if args.command == "nautilus-runtime-status":
        runtime_probe = inspect_nautilus_runtime()
        print(json.dumps(runtime_probe, indent=2, default=str))
        return 0 if runtime_probe["status"] == "PASS" else 1
    if args.command == "canary-status":
        config = load_config(args.config)
        status = inspect_pinned_reference(args.reference)
        decision = ControlledLiveCanary(config).assess(
            reference=status,
            adapter_ready=args.adapter_ready,
            reconciliation_ready=args.reconciliation_ready,
            source_health_ok=args.source_health_ok,
            circuit_breaker_clear=args.breaker_clear,
        )
        print(json.dumps({"status": "ARMED" if decision.armed else "BLOCKED", **decision.__dict__}, indent=2, default=str))
        return 0 if decision.armed else 1
    if args.command == "replay-health":
        replay = MarketReplay()
        if len(args.path) == 1 and args.expected_venues is None:
            single_report = replay.run(args.path[0])
            healthy = single_report.healthy
            payload = {"status": "PASS" if healthy else "BLOCKED", **single_report.__dict__}
        else:
            multi_report = replay.run_many(args.path, expected_venues=args.expected_venues or tuple(Venue))
            healthy = multi_report.healthy
            payload = {"status": "PASS" if healthy else "BLOCKED", **multi_report.__dict__}
        print(json.dumps(payload, indent=2, default=str))
        return 0 if healthy else 1
    if args.command == "collect-public":
        config = load_config(args.config)
        errors = validate_config(config)
        if errors:
            print(json.dumps({"status": "BLOCKED", "errors": errors}))
            return 1
        if args.fixture:
            class FixtureSource:
                def __init__(self, venue: Venue, symbol: str, bid: float, ask: float) -> None:
                    self.venue, self.symbol, self.bid, self.ask = venue, symbol, bid, ask
                    self.sequence = 0

                def fetch(self, receive_ts: int | None = None) -> RawMarketEvent:
                    ts = receive_ts or utc_now_ms()
                    self.sequence += 1
                    return RawMarketEvent(self.venue, self.symbol, ts, ts, self.sequence, self.bid, self.ask, 1.0, 1.0)

            sources: list[PublicSnapshotSource] = [FixtureSource(Venue.BINANCE, "BTCUSDT", 99_999.0, 100_001.0), FixtureSource(Venue.HYPERLIQUID, "BTC", 100_000.0, 100_002.0)]
        else:
            sources = [BinanceBookTickerSource(), HyperliquidL2Source()]
        manifest = PublicMarketCollector(config.data_root, sources).run(args.iterations, args.interval_s)
        collection_status = "PASS" if manifest["health_ready"] else "BLOCKED"
        print(json.dumps({"status": collection_status, **manifest}, indent=2, default=str))
        return 0 if manifest["health_ready"] else 1
    if args.command == "collect-continuous":
        config = load_config(args.config)
        errors = validate_config(config)
        if errors:
            print(json.dumps({"status": "BLOCKED", "errors": errors}))
            return 1
        if not args.fixture:
            print(json.dumps({"status": "BLOCKED", "reason": "requires injected Nautilus dataset stream; use --fixture for bounded schema smoke"}, indent=2))
            return 1

        class FixtureDatasetSource:
            def __init__(self, dataset: str, venue: Venue, symbol: str, sequence_required: bool = True) -> None:
                self.dataset, self.venue, self.symbol = dataset, venue, symbol
                self.sequence = 0
                self.sequence_required = sequence_required

            def fetch(self, receive_ts: int | None = None) -> DatasetObservation:
                ts = receive_ts or utc_now_ms()
                self.sequence += 1
                return DatasetObservation(
                    dataset=self.dataset,
                    venue=self.venue,
                    symbol=self.symbol,
                    ts_exchange=ts,
                    ts_receive=ts,
                    sequence=self.sequence if self.sequence_required else None,
                    payload={"fixture": True, "dataset": self.dataset, "sequence": self.sequence},
                    sequence_required=self.sequence_required,
                )

        datasets = ("bbo", "l2", "trades", "mark_index", "funding", "open_interest", "fees", "instrument_metadata")
        dataset_sources = [
            FixtureDatasetSource(dataset, venue, "BTC-PERP", sequence_required=dataset not in {"fees", "instrument_metadata"})
            for venue in (Venue.LIGHTER, Venue.BINANCE, Venue.HYPERLIQUID)
            for dataset in datasets
        ]
        collector = ContinuousResearchCollector(
            config.data_root,
            dataset_sources,
            slug="perp_structural_alpha_fixture",
            expected_datasets=datasets,
        )
        manifest = collector.run(args.iterations, args.interval_s)
        print(json.dumps({"status": "PASS" if manifest["health_ready"] else "BLOCKED", **manifest}, indent=2, default=str))
        return 0 if manifest["health_ready"] else 1
    if args.command == "collect-nautilus":
        config = load_config(args.config)
        errors = validate_config(config)
        if errors:
            print(json.dumps({"status": "BLOCKED", "errors": errors}))
            return 1
        try:
            manifest = NautilusContinuousRuntime(config.data_root, window_s=args.window_s, slug=args.slug).run()
        except Exception as exc:
            print(json.dumps({"status": "BLOCKED", "reason": f"{type(exc).__name__}:{exc}", "research_only": True, "orders_submitted": False}, indent=2))
            return 1
        print(json.dumps({"status": "PASS" if manifest["health_ready"] else "BLOCKED", **manifest}, indent=2, default=str))
        return 0 if manifest["health_ready"] else 1
    if args.command == "collect-nautilus-windows":
        config = load_config(args.config)
        errors = validate_config(config)
        if errors:
            print(json.dumps({"status": "BLOCKED", "errors": errors}))
            return 1
        try:
            report = collect_nautilus_windows(
                config.data_root,
                window_s=args.window_s,
                windows=args.windows,
                interval_s=args.interval_s,
                slug=args.slug,
            )
        except Exception as exc:
            print(json.dumps({"status": "BLOCKED", "reason": f"{type(exc).__name__}:{exc}", "research_only": True, "orders_submitted": False}, indent=2))
            return 1
        print(json.dumps(report, indent=2, default=str))
        return 0 if report["status"] == "PASS" else 1
    if args.command == "verify-continuous":
        config = load_config(args.config)
        errors = validate_config(config)
        if errors:
            print(json.dumps({"status": "BLOCKED", "errors": errors}))
            return 1
        try:
            continuous_report = verify_continuous_retention(config.data_root, slug=args.slug)
            payload = {"status": "PASS" if continuous_report.healthy else "BLOCKED", **replay_to_dict(continuous_report), "research_only": True, "orders_submitted": False}
        except Exception as exc:
            print(json.dumps({"status": "BLOCKED", "reason": f"{type(exc).__name__}:{exc}", "research_only": True, "orders_submitted": False}, indent=2))
            return 1
        print(json.dumps(payload, indent=2, default=str))
        return 0 if continuous_report.healthy else 1
    if args.command == "run-paper":
        config = load_config(args.config)
        errors = validate_config(config)
        if errors or config.runtime_mode is not RuntimeMode.PAPER:
            print(json.dumps({"status": "BLOCKED", "errors": errors or ["config runtime.mode must be PAPER"]}, indent=2))
            return 1
        now = utc_now_ms()
        normalizer = MarketDataNormalizer()
        external = [
            normalizer.normalize(RawMarketEvent(Venue.BINANCE, "BTCUSDT", now, now, 1, 99_999.0, 100_001.0, 5.0, 5.0)),
            normalizer.normalize(RawMarketEvent(Venue.HYPERLIQUID, "BTC", now, now, 1, 100_000.0, 100_002.0, 5.0, 5.0)),
        ]
        local = normalizer.normalize(RawMarketEvent(Venue.LIGHTER, "BTC-PERP", now, now, 1, 99_899.0, 99_901.0, 2.0, 2.0))
        risk = RiskGate(RiskLimits(max_unhedged_notional=config.max_unhedged_notional, max_unhedged_age_ms=config.max_unhedged_age_ms, max_order_notional=config.max_order_notional, max_unknown_commands=config.max_unknown_commands))
        ledger = LedgerRepository(config.ledger_path)
        paper_runtime = PaperRuntime(
            ShadowRuntime(
                CompositeFairEngine(FairEngineConfig(max_age_ms=config.fair_max_age_ms)),
                FeatureEngine(),
                risk,
                OneSidedMakerPolicy(QuotePolicyConfig(minimum_edge_bps=config.quote_min_edge_bps)),
            ),
            ExecutionCoordinator(
                ledger,
                risk,
                PaperExecutionAdapter(Venue.LIGHTER, config.paper_fill_ratio, config.paper_slippage_bps),
                PaperExecutionAdapter(Venue.BINANCE, config.paper_fill_ratio, config.paper_slippage_bps),
            ),
        )
        result = paper_runtime.step(external, local, 0.0, now)
        ledger.close()
        print(json.dumps({"status": "PAPER_READY", **result}, indent=2, default=str))
        return 0
    if args.command == "run-shadow":
        config = load_config(args.config)
        errors = validate_config(config)
        if errors:
            print(json.dumps({"status": "BLOCKED", "errors": errors}))
            return 1
        now = utc_now_ms()
        normalizer = MarketDataNormalizer()
        external = [
            normalizer.normalize(RawMarketEvent(Venue.BINANCE, "BTCUSDT", now, now, 1, 99_999.0, 100_001.0, 5.0, 5.0)),
            normalizer.normalize(RawMarketEvent(Venue.HYPERLIQUID, "BTC", now, now, 1, 100_000.0, 100_002.0, 5.0, 5.0)),
        ]
        local = normalizer.normalize(RawMarketEvent(Venue.LIGHTER, "BTC-PERP", now, now, 1, 99_899.0, 99_901.0, 2.0, 2.0))
        runtime = ShadowRuntime(
            CompositeFairEngine(FairEngineConfig(max_age_ms=config.fair_max_age_ms)),
            FeatureEngine(),
            RiskGate(RiskLimits(max_unhedged_notional=config.max_unhedged_notional, max_order_notional=config.max_order_notional)),
            OneSidedMakerPolicy(QuotePolicyConfig(minimum_edge_bps=config.quote_min_edge_bps)),
        )
        result = runtime.evaluate(external, local, 0.0, now)
        print(json.dumps({"status": "SHADOW_READY", **result}, indent=2, default=str))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
