from perp_alpha.analytics.markout import MarkoutEngine
from perp_alpha.analytics.pnl_attribution import PnLAttributor
from perp_alpha.domain.enums import ExecutionStatus, Venue
from perp_alpha.domain.models import FillReceipt, HedgeReceipt
from perp_alpha.funding.normalization import FundingNormalizer
from perp_alpha.rewards.model import RewardModel


def fill(side="buy"):
    return FillReceipt("fill-1", Venue.LIGHTER, "trade-1", "order-1", "client-1", "BTC-PERP", side, 100.0, 1.0, 0.1, 1000, 1000, "maker", "hash")


def test_markout_sign_is_positive_when_bad_for_maker():
    assert MarkoutEngine.adverse_markout_bps(fill("buy"), 99.0) > 0
    assert MarkoutEngine.adverse_markout_bps(fill("sell"), 101.0) > 0


def test_reward_is_separate_from_base_edge():
    reward = RewardModel().estimate(Venue.LIGHTER, "epoch", 100, 0.5, {"bear": 0.1, "base": 1.0, "bull": 2.0}, 1000, 1000)
    assert reward.estimated_reward_bps["base"] == 500.0


def test_funding_missing_formula_is_unknown():
    observation = FundingNormalizer().normalize(Venue.BINANCE, "BTC-PERP", 0.001, 28_800, 2000, None, None, 1500, 1500, None)
    assert observation.normalized_rate_per_second is None
    assert observation.data_confidence == 0.0


def test_pnl_attribution_has_base_and_reward_columns():
    hedge = HedgeReceipt("hedge-1", "attempt-1", "order-2", "trade-2", 1.0, 1.0, 101.0, 0.1, ExecutionStatus.FILLED, 1000, 1001, 1002)
    pnl = PnLAttributor().attribute(fill(), [hedge], markout_bps=2.0)
    assert pnl.ev_without_reward_bps < pnl.maker_spread_capture_bps
