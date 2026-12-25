from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from .enums import ExecutionStatus, HealthStatus, QuoteSide, Venue


def utc_now_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)


@dataclass(frozen=True)
class SourceHealth:
    status: HealthStatus = HealthStatus.UNKNOWN
    last_event_ts: int | None = None
    last_receive_ts: int | None = None
    gap_count: int = 0
    disconnect_count: int = 0
    reason: str | None = None

    def age_ms(self, now_ms: int | None = None) -> int | None:
        if self.last_receive_ts is None:
            return None
        return max(0, (now_ms if now_ms is not None else utc_now_ms()) - self.last_receive_ts)

    def is_healthy(self, now_ms: int | None = None, max_age_ms: int = 1_000) -> bool:
        age = self.age_ms(now_ms)
        return (
            self.status is HealthStatus.HEALTHY
            and age is not None
            and age <= max_age_ms
            and self.gap_count == 0
        )


@dataclass(frozen=True)
class MarketSnapshot:
    venue: Venue
    canonical_symbol: str
    ts_exchange: int | None
    ts_receive: int
    sequence: int | None
    bid: float | None
    ask: float | None
    bid_qty: float | None = None
    ask_qty: float | None = None
    mid: float | None = None
    microprice: float | None = None
    mark: float | None = None
    index: float | None = None
    spread_bps: float | None = None
    funding_rate: float | None = None
    funding_interval_s: int | None = None
    next_funding_ts: int | None = None
    open_interest: float | None = None
    previous_sequence: int | None = None
    source_health: SourceHealth = field(default_factory=SourceHealth)
    source_reason: str | None = None

    def __post_init__(self) -> None:
        if self.bid is not None and self.bid <= 0:
            raise ValueError("bid must be positive when present")
        if self.ask is not None and self.ask <= 0:
            raise ValueError("ask must be positive when present")
        if self.bid is not None and self.ask is not None and self.ask < self.bid:
            raise ValueError("ask cannot be below bid")
        if self.ts_receive < 0:
            raise ValueError("ts_receive must be epoch milliseconds")

    @property
    def usable_bbo(self) -> bool:
        return self.bid is not None and self.ask is not None and self.ask >= self.bid


@dataclass(frozen=True)
class FairContributor:
    venue: Venue
    price: float | None
    weight: float
    age_ms: int | None
    spread_bps: float | None
    depth: float | None
    reliability: float
    included: bool
    exclusion_reason: str | None = None


@dataclass(frozen=True)
class FairPrice:
    symbol: str
    price: float | None
    confidence: float
    contributors: tuple[FairContributor, ...]
    dispersion_bps: float | None
    ts_event: int
    ts_receive: int
    version: str
    trusted: bool
    reason: str | None = None


@dataclass(frozen=True)
class AlphaOpportunity:
    opportunity_id: str
    strategy_type: str
    symbol: str
    venue_long: Venue | None
    venue_short: Venue | None
    local_mispricing_bps: float | None
    basis_edge_bps: float | None
    funding_edge_bps: float | None
    maker_rebate_bps: float
    reward_estimate_bps: float
    expected_markout_bps: float | None
    hedge_cost_bps: float | None
    execution_cost_bps: float | None
    ev_without_reward_bps: float | None
    ev_with_reward_bps: float | None
    confidence: float
    created_at: int
    expires_at: int
    feature_version: str
    fee_version: str
    fair_version: str
    data_health: str
    execution_enabled: bool = False


@dataclass(frozen=True)
class OrderIntent:
    intent_id: str
    strategy_id: str
    causal_parent_id: str | None
    venue: Venue
    symbol: str
    side: str
    quantity: float
    limit_price: float | None
    post_only: bool
    reduce_only: bool
    client_order_id: str
    created_at: int
    expires_at: int | None
    policy_version: str
    risk_decision_id: str


@dataclass(frozen=True)
class FillReceipt:
    fill_id: str
    venue: Venue
    venue_trade_id: str | None
    order_id: str
    client_order_id: str | None
    symbol: str
    side: str
    price: float
    quantity: float
    fee: float | None
    ts_exchange: int | None
    ts_receive: int
    maker_taker: str | None
    raw_receipt_hash: str
    provisional: bool = False


@dataclass(frozen=True)
class HedgeIntent:
    hedge_intent_id: str
    parent_fill_id: str
    parent_venue_trade_id: str | None
    symbol: str
    hedge_venue: Venue
    side: str
    quantity: float
    urgency: str
    max_slippage_bps: float
    deadline: int
    retry_budget: int
    created_at: int


@dataclass(frozen=True)
class HedgeReceipt:
    hedge_intent_id: str
    hedge_attempt_id: str
    venue_order_id: str | None
    venue_trade_id: str | None
    requested_qty: float
    filled_qty: float
    avg_price: float | None
    fee: float | None
    status: ExecutionStatus
    ts_submit: int
    ts_ack: int | None = None
    ts_fill: int | None = None
    reason: str | None = None


@dataclass(frozen=True)
class RiskDecision:
    risk_decision_id: str
    approved: bool
    reason_code: str
    max_qty: float
    max_notional: float
    fair_age_ms: int | None
    venue_health: str
    inventory: float
    unhedged_notional: float
    config_version: str


@dataclass(frozen=True)
class UnhedgedExposure:
    symbol: str
    maker_filled_qty: float
    hedged_qty: float
    residual_qty: float
    residual_notional: float
    age_ms: int


@dataclass(frozen=True)
class QuoteDecision:
    side: QuoteSide
    price: float | None
    quantity: float
    ttl_ms: int
    reason_codes: tuple[str, ...]
    fair_version: str | None
    expected_edge_bps: float | None
    created_at: int


@dataclass(frozen=True)
class RewardEstimate:
    venue: Venue
    epoch: str
    expected_points: float | None
    token_probability: float | None
    token_value_scenario: dict[str, float | None]
    estimated_reward_bps: dict[str, float | None]
    confidence: float
    source_as_of: int | None


@dataclass(frozen=True)
class FundingObservation:
    venue: Venue
    symbol: str
    raw_rate: float | None
    funding_interval_s: int | None
    normalized_rate_per_second: float | None
    settlement_ts: int | None
    calculation_window: str | None
    cap: float | None
    available_at: int | None
    receipt_ts: int
    formula_version: str | None
    data_confidence: float
    reason: str | None = None


@dataclass(frozen=True)
class FeatureSnapshot:
    ts_receive: int
    external_velocity_100ms: float | None
    external_velocity_500ms: float | None
    external_velocity_1s: float | None
    local_velocity: float | None
    book_imbalance: float | None
    microprice_deviation_bps: float | None
    aggressive_buy_volume: float | None
    aggressive_sell_volume: float | None
    cvd: float | None
    spread_bps: float | None
    depth: float | None
    realized_volatility: float | None
    trade_intensity: float | None
    local_fair_deviation_bps: float | None
    local_lag: float | None
