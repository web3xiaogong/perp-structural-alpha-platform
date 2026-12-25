from __future__ import annotations

from dataclasses import dataclass

from perp_alpha.domain.enums import CircuitScope


@dataclass(frozen=True)
class CircuitEvent:
    scope: CircuitScope
    key: str
    reason: str
    ts: int


class CircuitBreaker:
    def __init__(self) -> None:
        self._tripped: dict[tuple[CircuitScope, str], CircuitEvent] = {}

    def trip(self, scope: CircuitScope, key: str, reason: str, ts: int) -> CircuitEvent:
        event = CircuitEvent(scope, key, reason, ts)
        self._tripped[(scope, key)] = event
        return event

    def reset(self, scope: CircuitScope, key: str) -> None:
        self._tripped.pop((scope, key), None)

    def is_tripped(self, scope: CircuitScope, key: str) -> bool:
        return (scope, key) in self._tripped or (CircuitScope.GLOBAL, "GLOBAL") in self._tripped

    def events(self) -> tuple[CircuitEvent, ...]:
        return tuple(self._tripped.values())

