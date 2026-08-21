from __future__ import annotations

from dataclasses import dataclass

from perp_alpha.ledger.repository import LedgerRepository


@dataclass(frozen=True)
class ReconciliationResult:
    status: str
    discrepancies: tuple[str, ...]


class ReconciliationService:
    def __init__(self, ledger: LedgerRepository) -> None:
        self.ledger = ledger

    def startup(self, venue: str, symbol: str, internal_position: float, venue_position: float | None, now_ms: int) -> ReconciliationResult:
        if venue_position is None:
            result = ReconciliationResult("RECONCILING", ("venue_position_unknown",))
        elif abs(internal_position - venue_position) > 1e-12:
            result = ReconciliationResult("RECONCILING", ("position_mismatch",))
        else:
            result = ReconciliationResult("READY", ())
        self.ledger.record_reconciliation(venue, symbol, result.status, {"internal": internal_position, "venue": venue_position, "discrepancies": result.discrepancies}, now_ms)
        return result

