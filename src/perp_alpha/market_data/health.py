from __future__ import annotations

from dataclasses import dataclass, replace

from perp_alpha.domain.enums import HealthStatus
from perp_alpha.domain.models import SourceHealth


@dataclass
class HealthTracker:
    """Sequence and connection health for one normalized source."""

    source: str
    state: SourceHealth = SourceHealth()
    _last_sequence: int | None = None
    _last_session_id: str | None = None

    def on_event(
        self,
        event_ts: int,
        receive_ts: int,
        sequence: int | None,
        session_id: str | None = None,
        previous_sequence: int | None = None,
    ) -> SourceHealth:
        gap = self.state.gap_count
        status = HealthStatus.HEALTHY if sequence is not None else HealthStatus.UNKNOWN
        reason = None if sequence is not None else "sequence_unavailable"
        # A reconnect may legitimately restart venue sequence numbering.  The
        # collector supplies a new session id so only in-session continuity is
        # checked; missing session ids retain the conservative legacy behavior.
        session_changed = session_id is not None and self._last_session_id is not None and session_id != self._last_session_id
        if sequence is not None and self._last_sequence is not None and not session_changed:
            continuity_ok = (
                self._last_sequence == previous_sequence
                if previous_sequence is not None
                else sequence == self._last_sequence + 1
            )
            if not continuity_ok:
                gap += 1
                status = HealthStatus.SEQUENCE_GAP
                reason = "sequence_gap"
        if sequence is not None:
            self._last_sequence = sequence
        if session_id is not None:
            self._last_session_id = session_id
        self.state = replace(
            self.state,
            status=status,
            last_event_ts=event_ts,
            last_receive_ts=receive_ts,
            gap_count=gap,
            reason=reason,
        )
        return self.state

    def disconnected(self, reason: str = "stream_disconnected") -> SourceHealth:
        self.state = replace(
            self.state,
            status=HealthStatus.DISCONNECTED,
            disconnect_count=self.state.disconnect_count + 1,
            reason=reason,
        )
        return self.state

    def reconciling(self) -> SourceHealth:
        self.state = replace(self.state, status=HealthStatus.RECONCILING, reason="reconciliation_required")
        return self.state
