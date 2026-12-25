from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from perp_alpha.domain.enums import RuntimeMode, Venue
from .models import Phase1Config


def _parse(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError("phase1 config is intentionally JSON-compatible YAML; invalid JSON/YAML fallback") from exc


def load_config(path: str | Path) -> Phase1Config:
    raw = _parse(Path(path))
    runtime = raw.get("runtime", {})
    fair = raw.get("fair", {})
    maker = raw.get("maker", {})
    hedge = raw.get("hedge", {})
    risk = raw.get("risk", {})
    quote = raw.get("quote_policy", {})
    storage = raw.get("storage", {})
    admission = raw.get("admission", {})
    execution = raw.get("execution", {})
    mode = RuntimeMode(str(runtime.get("mode", "RESEARCH")).upper())
    live_enabled = bool(runtime.get("enable_live_execution", False))
    root = Path(os.environ.get("CRYPTO_RESEARCH_DATA_ROOT", storage.get("data_root", r"E:\CryptoResearchDataLake")))
    ledger_path = Path(storage.get("ledger_path", "health/perp_structural_alpha/ledger.sqlite3"))
    if not ledger_path.is_absolute():
        ledger_path = root / ledger_path
    return Phase1Config(
        runtime_mode=mode,
        live_execution_enabled=live_enabled,
        symbols=tuple(raw.get("symbols", ["BTC-PERP"])),
        fair_contributors=tuple(Venue(value) for value in fair.get("contributors", ["binance", "hyperliquid"])),
        maker_venue=Venue(maker.get("venue", "lighter")),
        hedge_venue=Venue(hedge.get("primary", "binance")),
        minimum_fair_contributors=int(fair.get("minimum_contributors", 2)),
        fair_max_age_ms=int(fair.get("max_age_ms", 1000)),
        max_unhedged_notional=float(risk.get("max_unhedged_notional", 100.0)),
        max_unhedged_age_ms=int(risk.get("max_unhedged_age_ms", 2000)),
        max_order_notional=float(risk.get("max_order_notional", 100.0)),
        quote_min_edge_bps=float(quote.get("minimum_edge_bps", 5.0)),
        data_root=root,
        ledger_path=ledger_path,
        min_cycles=int(admission.get("min_cycles", 1000)),
        min_sessions=int(admission.get("min_sessions", 20)),
        min_oos_sessions=int(admission.get("min_oos_sessions", 5)),
        confidence_threshold=float(admission.get("confidence_threshold", 0.95)),
        execution_enabled=mode in {RuntimeMode.PAPER, RuntimeMode.TESTNET, RuntimeMode.CONTROLLED_LIVE},
        execution_adapter=str(execution.get("adapter", "none")).lower(),
        testnet_execution_enabled=bool(execution.get("enable_testnet", False)),
        controlled_live_ack=bool(execution.get("controlled_live_ack", False)),
        canary_id=str(execution["canary_id"]) if execution.get("canary_id") else None,
        max_unknown_commands=int(risk.get("max_unknown_commands", 0)),
        paper_fill_ratio=float(execution.get("paper_fill_ratio", 1.0)),
        paper_slippage_bps=float(execution.get("paper_slippage_bps", 0.0)),
    )


def validate_config(config: Phase1Config) -> list[str]:
    errors: list[str] = []
    if config.symbols != ("BTC-PERP",):
        errors.append("Phase 1 runtime must enable BTC-PERP only")
    if set(config.fair_contributors) != {Venue.BINANCE, Venue.HYPERLIQUID}:
        errors.append("Phase 1 fair contributors must be Binance and Hyperliquid")
    if config.maker_venue is not Venue.LIGHTER:
        errors.append("Phase 1 maker venue must be Lighter")
    if config.hedge_venue is not Venue.BINANCE:
        errors.append("Phase 1 primary hedge must be Binance")
    if config.runtime_mode in {RuntimeMode.RESEARCH, RuntimeMode.SHADOW}:
        if config.execution_enabled or config.live_execution_enabled:
            errors.append("research/shadow modes cannot enable execution")
        if config.execution_adapter not in {"none", "paper"}:
            errors.append("research/shadow modes only allow none or paper adapter")
    elif config.runtime_mode is RuntimeMode.PAPER:
        if config.live_execution_enabled or config.execution_adapter != "paper":
            errors.append("paper mode requires execution.adapter=paper and live=false")
    elif config.runtime_mode is RuntimeMode.TESTNET:
        if config.live_execution_enabled:
            errors.append("testnet mode cannot set enable_live_execution")
        if not config.testnet_execution_enabled:
            errors.append("testnet mode requires execution.enable_testnet=true")
        if config.execution_adapter != "nautilus_pinned":
            errors.append("testnet mode requires execution.adapter=nautilus_pinned")
    elif config.runtime_mode is RuntimeMode.CONTROLLED_LIVE:
        if not config.live_execution_enabled:
            errors.append("controlled live requires runtime.enable_live_execution=true")
        if not config.controlled_live_ack:
            errors.append("controlled live requires execution.controlled_live_ack=true")
        if not config.canary_id:
            errors.append("controlled live requires a non-empty execution.canary_id")
        if config.execution_adapter != "nautilus_pinned":
            errors.append("controlled live requires execution.adapter=nautilus_pinned")
        if config.max_order_notional > 100.0:
            errors.append("controlled live max_order_notional must be <= 100")
        if config.max_unhedged_notional > 100.0:
            errors.append("controlled live max_unhedged_notional must be <= 100")
        if config.max_unknown_commands != 0:
            errors.append("controlled live max_unknown_commands must remain 0")
    if config.max_unhedged_notional <= 0 or config.max_order_notional <= 0:
        errors.append("risk notional limits must be positive")
    if not 0 < config.paper_fill_ratio <= 1:
        errors.append("paper_fill_ratio must be in (0, 1]")
    if config.paper_slippage_bps < 0:
        errors.append("paper_slippage_bps must be non-negative")
    if config.min_cycles <= 0 or config.min_sessions <= 0 or config.min_oos_sessions <= 0:
        errors.append("admission sample requirements must be positive")
    try:
        from perp_alpha.storage.paths import resolve_data_root
        resolve_data_root(config.data_root, require_writable=True)
    except RuntimeError as exc:
        errors.append(str(exc))
    return errors
