from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from perp_alpha.domain.enums import RuntimeMode, Venue


@dataclass(frozen=True)
class Phase1Config:
    runtime_mode: RuntimeMode = RuntimeMode.RESEARCH
    live_execution_enabled: bool = False
    symbols: tuple[str, ...] = ("BTC-PERP",)
    fair_contributors: tuple[Venue, ...] = (Venue.BINANCE, Venue.HYPERLIQUID)
    maker_venue: Venue = Venue.LIGHTER
    hedge_venue: Venue = Venue.BINANCE
    minimum_fair_contributors: int = 2
    fair_max_age_ms: int = 1_000
    max_unhedged_notional: float = 100.0
    max_unhedged_age_ms: int = 2_000
    max_order_notional: float = 100.0
    quote_min_edge_bps: float = 5.0
    data_root: Path = Path(r"E:\CryptoResearchDataLake")
    ledger_path: Path = Path("state/ledger.sqlite3")
    min_cycles: int = 1_000
    min_sessions: int = 20
    min_oos_sessions: int = 5
    confidence_threshold: float = 0.95
    execution_enabled: bool = False
    execution_adapter: str = "none"
    testnet_execution_enabled: bool = False
    controlled_live_ack: bool = False
    canary_id: str | None = None
    max_unknown_commands: int = 0
    paper_fill_ratio: float = 1.0
    paper_slippage_bps: float = 0.0
