from __future__ import annotations

import argparse
import json

from perp_alpha.admission import AdmissionFramework
from perp_alpha.config.loader import load_config, validate_config
from perp_alpha.domain.enums import AdmissionStage, Venue
from perp_alpha.domain.models import utc_now_ms
from perp_alpha.fair.engine import CompositeFairEngine, FairEngineConfig
from perp_alpha.features.engine import FeatureEngine
from perp_alpha.ledger.repository import LedgerRepository
from perp_alpha.market_data.normalizer import MarketDataNormalizer, RawMarketEvent
from perp_alpha.risk.gate import RiskGate, RiskLimits
from perp_alpha.runtime.shadow import ShadowRuntime
from perp_alpha.strategy.maker.policy import OneSidedMakerPolicy, QuotePolicyConfig


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="perp-alpha")
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate-config")
    validate.add_argument("--config", default="configs/phase1.example.yaml")
    shadow = sub.add_parser("run-shadow")
    shadow.add_argument("--config", default="configs/phase1.example.yaml")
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
        print(json.dumps({"status": "PASS" if not errors else "BLOCKED", "errors": errors, "live_execution": False}, indent=2))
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
