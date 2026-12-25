from __future__ import annotations

from perp_alpha.domain.ids import new_id
from perp_alpha.domain.models import AlphaOpportunity, FundingObservation, utc_now_ms


class FundingBasisScanner:
    """Observe-only scanner: opportunities are never executable in Phase 1."""

    def scan(
        self,
        symbol: str,
        long_funding: FundingObservation,
        short_funding: FundingObservation,
        expected_basis_convergence_bps: float | None,
        estimated_entry_cost_bps: float | None,
        estimated_exit_cost_bps: float | None,
        ttl_ms: int = 5_000,
    ) -> AlphaOpportunity:
        now = utc_now_ms()
        funding_edge = None
        if long_funding.normalized_rate_per_second is not None and short_funding.normalized_rate_per_second is not None:
            funding_edge = (short_funding.normalized_rate_per_second - long_funding.normalized_rate_per_second) * 86_400 * 10_000
        execution = None if estimated_entry_cost_bps is None or estimated_exit_cost_bps is None else estimated_entry_cost_bps + estimated_exit_cost_bps
        base = None
        if funding_edge is not None and expected_basis_convergence_bps is not None and execution is not None:
            base = funding_edge + expected_basis_convergence_bps - execution
        return AlphaOpportunity(
            opportunity_id=new_id("opp"),
            strategy_type="FUNDING_BASIS_RV",
            symbol=symbol,
            venue_long=long_funding.venue,
            venue_short=short_funding.venue,
            local_mispricing_bps=None,
            basis_edge_bps=expected_basis_convergence_bps,
            funding_edge_bps=funding_edge,
            maker_rebate_bps=0.0,
            reward_estimate_bps=0.0,
            expected_markout_bps=None,
            hedge_cost_bps=execution,
            execution_cost_bps=execution,
            ev_without_reward_bps=base,
            ev_with_reward_bps=base,
            confidence=min(long_funding.data_confidence, short_funding.data_confidence),
            created_at=now,
            expires_at=now + ttl_ms,
            feature_version="funding-v1",
            fee_version="unknown",
            fair_version="not_applicable",
            data_health="OBSERVE_ONLY",
            execution_enabled=False,
        )

