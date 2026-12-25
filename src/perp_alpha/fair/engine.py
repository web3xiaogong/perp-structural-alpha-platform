from __future__ import annotations

import statistics
from dataclasses import dataclass
from typing import Iterable

from perp_alpha.domain.enums import Venue
from perp_alpha.domain.models import FairContributor, FairPrice, MarketSnapshot


@dataclass(frozen=True)
class FairEngineConfig:
    contributors: tuple[Venue, ...] = (Venue.BINANCE, Venue.HYPERLIQUID)
    max_age_ms: int = 1_000
    minimum_contributors: int = 2
    max_dispersion_bps: float = 20.0
    outlier_mad_multiplier: float = 6.0
    version: str = "fair-v1"


def _price(snapshot: MarketSnapshot) -> float | None:
    return snapshot.microprice or snapshot.mid


class CompositeFairEngine:
    def __init__(self, config: FairEngineConfig = FairEngineConfig()) -> None:
        self.config = config

    def compute(
        self,
        snapshots: Iterable[MarketSnapshot],
        now_ms: int,
        symbol: str = "BTC-PERP",
    ) -> FairPrice:
        by_venue = {snapshot.venue: snapshot for snapshot in snapshots}
        candidates: list[tuple[MarketSnapshot, float, int | None]] = []
        contributors: list[FairContributor] = []
        for venue in self.config.contributors:
            snap = by_venue.get(venue)
            if snap is None:
                contributors.append(FairContributor(venue, None, 0.0, None, None, None, 0.0, False, "missing"))
                continue
            age = snap.source_health.age_ms(now_ms)
            price = _price(snap)
            if price is None:
                contributors.append(FairContributor(venue, None, 0.0, age, snap.spread_bps, None, 0.0, False, "missing_bbo"))
                continue
            if not snap.source_health.is_healthy(now_ms, self.config.max_age_ms):
                contributors.append(
                    FairContributor(venue, price, 0.0, age, snap.spread_bps, None, 0.0, False, snap.source_reason or snap.source_health.status.value)
                )
                continue
            depth = (snap.bid_qty or 0.0) + (snap.ask_qty or 0.0)
            reliability = 1.0
            spread_penalty = max(snap.spread_bps or 1.0, 0.5)
            freshness = max(0.0, 1.0 - (age or 0) / self.config.max_age_ms)
            weight = max(depth, 1.0) * max(freshness, 0.01) * reliability / spread_penalty**2
            candidates.append((snap, weight, age))

        if not candidates:
            return self._untrusted(symbol, now_ms, contributors, "no_healthy_contributors")
        prices = [(_price(snap) or 0.0) for snap, _, _ in candidates]
        median = statistics.median(prices)
        deviations = [abs(price - median) for price in prices]
        mad = statistics.median(deviations)
        scale = max(mad, median * 1e-6)
        included: list[tuple[MarketSnapshot, float, int | None]] = []
        for snap, weight, age in candidates:
            price = _price(snap) or 0.0
            robust_z = abs(price - median) / scale
            if robust_z > self.config.outlier_mad_multiplier:
                contributors.append(FairContributor(snap.venue, price, 0.0, age, snap.spread_bps, (snap.bid_qty or 0) + (snap.ask_qty or 0), 1.0, False, "outlier"))
            else:
                included.append((snap, weight, age))
        for snap, weight, age in included:
            contributors.append(FairContributor(snap.venue, _price(snap), weight, age, snap.spread_bps, (snap.bid_qty or 0) + (snap.ask_qty or 0), 1.0, True))
        if len(included) < self.config.minimum_contributors:
            return self._untrusted(symbol, now_ms, tuple(contributors), "insufficient_contributors")
        weight_sum = sum(weight for _, weight, _ in included)
        fair = sum((_price(snap) or 0.0) * weight for snap, weight, _ in included) / weight_sum
        dispersion = (max(_price(snap) or fair for snap, _, _ in included) - min(_price(snap) or fair for snap, _, _ in included)) / fair * 10_000
        confidence = min(1.0, len(included) / 3.0) * max(0.0, 1.0 - dispersion / max(self.config.max_dispersion_bps, 1.0))
        trusted = dispersion <= self.config.max_dispersion_bps
        return FairPrice(symbol, fair, confidence, tuple(contributors), dispersion, now_ms, now_ms, self.config.version, trusted, None if trusted else "dispersion_too_high")

    def _untrusted(self, symbol: str, now_ms: int, contributors: Iterable[FairContributor], reason: str) -> FairPrice:
        return FairPrice(symbol, None, 0.0, tuple(contributors), None, now_ms, now_ms, self.config.version, False, reason)

