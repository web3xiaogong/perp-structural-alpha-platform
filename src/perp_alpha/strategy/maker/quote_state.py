from __future__ import annotations

from enum import Enum


class QuoteState(str, Enum):
    IDLE = "IDLE"
    GUARD_OK = "GUARD_OK"
    QUOTE_PENDING = "QUOTE_PENDING"
    WORKING = "WORKING"
    CANCEL_PENDING = "CANCEL_PENDING"
    PARTIAL_FILL = "PARTIAL_FILL"
    FILLED = "FILLED"
    HEDGE_PENDING = "HEDGE_PENDING"
    HEDGED = "HEDGED"
    UNKNOWN = "UNKNOWN"
    RISK_HALT = "RISK_HALT"


class QuoteLifecycle:
    def __init__(self) -> None:
        self.state = QuoteState.IDLE

    def transition(self, event: str) -> QuoteState:
        allowed = {
            QuoteState.IDLE: {"guard_ok": QuoteState.GUARD_OK},
            QuoteState.GUARD_OK: {"quote_pending": QuoteState.QUOTE_PENDING, "quote_off": QuoteState.IDLE},
            QuoteState.QUOTE_PENDING: {"submitted": QuoteState.WORKING, "rejected": QuoteState.IDLE},
            QuoteState.WORKING: {"cancel": QuoteState.CANCEL_PENDING, "partial_fill": QuoteState.PARTIAL_FILL, "fill": QuoteState.FILLED, "disconnect": QuoteState.UNKNOWN},
            QuoteState.CANCEL_PENDING: {"cancel_ack": QuoteState.IDLE, "partial_fill": QuoteState.PARTIAL_FILL, "fill": QuoteState.FILLED, "disconnect": QuoteState.UNKNOWN},
            QuoteState.PARTIAL_FILL: {"hedge": QuoteState.HEDGE_PENDING, "cancel": QuoteState.CANCEL_PENDING, "fill": QuoteState.FILLED},
            QuoteState.FILLED: {"hedge": QuoteState.HEDGE_PENDING},
            QuoteState.HEDGE_PENDING: {"hedged": QuoteState.HEDGED, "unknown": QuoteState.UNKNOWN, "reject": QuoteState.RISK_HALT},
            QuoteState.HEDGED: {"close": QuoteState.IDLE, "requote": QuoteState.WORKING},
            QuoteState.UNKNOWN: {"reconciled": QuoteState.IDLE, "halt": QuoteState.RISK_HALT},
            QuoteState.RISK_HALT: {"reset": QuoteState.IDLE},
        }
        try:
            self.state = allowed[self.state][event]
        except KeyError as exc:
            raise ValueError(f"invalid quote transition {self.state.value} --{event}--> ?") from exc
        return self.state

