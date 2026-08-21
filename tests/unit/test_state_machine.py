import pytest

from perp_alpha.strategy.maker.quote_state import QuoteLifecycle


def test_cancel_fill_race_still_reaches_hedge():
    state = QuoteLifecycle()
    state.transition("guard_ok")
    state.transition("quote_pending")
    state.transition("submitted")
    state.transition("cancel")
    state.transition("fill")
    assert state.state.value == "FILLED"
    state.transition("hedge")
    assert state.state.value == "HEDGE_PENDING"


def test_invalid_transition_fails_closed():
    with pytest.raises(ValueError):
        QuoteLifecycle().transition("fill")

