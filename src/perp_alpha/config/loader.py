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
    mode = RuntimeMode(str(runtime.get("mode", "RESEARCH")).upper())
    live_enabled = bool(runtime.get("enable_live_execution", False))
    if live_enabled or mode.can_submit:
        raise ValueError("live execution is hard-disabled in this implementation")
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
        execution_enabled=False,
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
    if config.live_execution_enabled or config.execution_enabled:
        errors.append("execution must remain disabled")
    if config.max_unhedged_notional <= 0 or config.max_order_notional <= 0:
        errors.append("risk notional limits must be positive")
    if config.min_cycles <= 0 or config.min_sessions <= 0 or config.min_oos_sessions <= 0:
        errors.append("admission sample requirements must be positive")
    try:
        from perp_alpha.storage.paths import resolve_data_root
        resolve_data_root(config.data_root, require_writable=True)
    except RuntimeError as exc:
        errors.append(str(exc))
    return errors
