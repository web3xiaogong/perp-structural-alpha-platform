from __future__ import annotations

from perp_alpha.domain.enums import Venue
from perp_alpha.domain.models import FundingObservation


class FundingNormalizer:
    def normalize(
        self,
        venue: Venue,
        symbol: str,
        raw_rate: float | None,
        funding_interval_s: int | None,
        settlement_ts: int | None,
        calculation_window: str | None,
        cap: float | None,
        available_at: int | None,
        receipt_ts: int,
        formula_version: str | None,
    ) -> FundingObservation:
        missing = []
        if raw_rate is None:
            missing.append("raw_rate")
        if not funding_interval_s or funding_interval_s <= 0:
            missing.append("funding_interval_s")
        if settlement_ts is None:
            missing.append("settlement_ts")
        if formula_version is None:
            missing.append("formula_version")
        if missing:
            normalized = None
        else:
            assert raw_rate is not None and funding_interval_s is not None
            normalized = raw_rate / funding_interval_s  # rate per second; no 8h assumption
        return FundingObservation(
            venue, symbol, raw_rate, funding_interval_s, normalized, settlement_ts,
            calculation_window, cap, available_at, receipt_ts, formula_version,
            0.0 if missing else 1.0, ",".join(missing) if missing else None,
        )
