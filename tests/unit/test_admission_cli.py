from perp_alpha.admission import AdmissionFramework
from perp_alpha.domain.enums import AdmissionStage


def test_live_and_economic_admission_are_always_blocked():
    framework = AdmissionFramework()
    evidence = {"live_authorization": True, "real_maker_fills": True, "real_hedge_fills": True, "oos_net_edge": True}
    assert framework.evaluate(AdmissionStage.CONTROLLED_LIVE_READY, evidence, 1).passed is False
    assert framework.evaluate(AdmissionStage.ECONOMICALLY_ADMITTED, evidence, 1).passed is False

