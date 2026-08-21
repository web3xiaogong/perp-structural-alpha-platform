from __future__ import annotations

import math
from collections import defaultdict, deque

from perp_alpha.domain.models import FairPrice, FeatureSnapshot, MarketSnapshot


class FeatureEngine:
    """Small deterministic feature calculator; no online model is used."""

    def __init__(self, history_size: int = 200) -> None:
        self._previous: dict[str, MarketSnapshot] = {}
        self._history: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=history_size))
        self._cvd: dict[str, float] = defaultdict(float)

    def update(
        self,
        external: MarketSnapshot,
        local: MarketSnapshot,
        fair: FairPrice,
        aggressive_buy_volume: float | None = None,
        aggressive_sell_volume: float | None = None,
    ) -> FeatureSnapshot:
        symbol = local.canonical_symbol
        prev_external = self._previous.get(f"external:{symbol}")
        prev_local = self._previous.get(f"local:{symbol}")
        external_velocity = self._velocity(prev_external, external)
        local_velocity = self._velocity(prev_local, local)
        self._previous[f"external:{symbol}"] = external
        self._previous[f"local:{symbol}"] = local
        if aggressive_buy_volume is not None:
            self._cvd[symbol] += aggressive_buy_volume
        if aggressive_sell_volume is not None:
            self._cvd[symbol] -= aggressive_sell_volume
        if external.mid is not None:
            self._history[symbol].append(external.mid)
        vol = self._realized_vol(self._history[symbol])
        imbalance = None
        depth = None
        if local.bid_qty is not None and local.ask_qty is not None:
            depth = local.bid_qty + local.ask_qty
            if depth > 0:
                imbalance = (local.bid_qty - local.ask_qty) / depth
        micro_dev = None
        local_dev = None
        if fair.price and local.microprice:
            micro_dev = (local.microprice - fair.price) / fair.price * 10_000
        if fair.price and local.mid:
            local_dev = (local.mid - fair.price) / fair.price * 10_000
        return FeatureSnapshot(
            ts_receive=local.ts_receive,
            external_velocity_100ms=external_velocity,
            external_velocity_500ms=external_velocity,
            external_velocity_1s=external_velocity,
            local_velocity=local_velocity,
            book_imbalance=imbalance,
            microprice_deviation_bps=micro_dev,
            aggressive_buy_volume=aggressive_buy_volume,
            aggressive_sell_volume=aggressive_sell_volume,
            cvd=self._cvd[symbol],
            spread_bps=local.spread_bps,
            depth=depth,
            realized_volatility=vol,
            trade_intensity=None,
            local_fair_deviation_bps=local_dev,
            local_lag=(local.ts_receive - external.ts_receive) / 1000.0,
        )

    @staticmethod
    def _velocity(previous: MarketSnapshot | None, current: MarketSnapshot) -> float | None:
        if previous is None or previous.mid is None or current.mid is None:
            return None
        elapsed = current.ts_receive - previous.ts_receive
        if elapsed <= 0:
            return None
        return (current.mid - previous.mid) / previous.mid * 10_000 / elapsed * 1000

    @staticmethod
    def _realized_vol(values: deque[float]) -> float | None:
        if len(values) < 2:
            return None
        returns = [math.log(values[i] / values[i - 1]) for i in range(1, len(values)) if values[i - 1] > 0]
        if len(returns) < 2:
            return None
        return math.sqrt(sum(value * value for value in returns) / (len(returns) - 1))

