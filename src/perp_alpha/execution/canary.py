from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from perp_alpha.config.models import Phase1Config
from perp_alpha.domain.enums import RuntimeMode

if TYPE_CHECKING:
    from perp_alpha.adapters.nautilus_bridge import NautilusReferenceStatus


@dataclass(frozen=True)
class CanaryDecision:
    armed: bool
    reasons: tuple[str, ...]
    canary_id: str | None


class ControlledLiveCanary:
    """Explicit arm/disarm boundary for tiny live experiments."""

    def __init__(self, config: Phase1Config) -> None:
        self.config = config
        self._decision = CanaryDecision(False, ("not_assessed",), config.canary_id)

    def assess(
        self,
        *,
        reference: NautilusReferenceStatus,
        adapter_ready: bool,
        reconciliation_ready: bool,
        source_health_ok: bool,
        circuit_breaker_clear: bool,
    ) -> CanaryDecision:
        reasons: list[str] = []
        if self.config.runtime_mode is not RuntimeMode.CONTROLLED_LIVE:
            reasons.append("runtime_mode_not_controlled_live")
        if not self.config.live_execution_enabled:
            reasons.append("live_execution_flag_false")
        if not self.config.controlled_live_ack:
            reasons.append("controlled_live_ack_missing")
        if not self.config.canary_id:
            reasons.append("canary_id_missing")
        if self.config.execution_adapter != "nautilus_pinned":
            reasons.append("pinned_nautilus_adapter_required")
        if not reference.matches:
            reasons.append(f"nautilus_reference_{reference.reason}")
        if not adapter_ready:
            reasons.append("execution_adapter_not_ready")
        if not reconciliation_ready:
            reasons.append("startup_reconciliation_not_ready")
        if not source_health_ok:
            reasons.append("source_health_not_ready")
        if not circuit_breaker_clear:
            reasons.append("circuit_breaker_tripped")
        if self.config.max_order_notional > 100.0:
            reasons.append("order_notional_cap_exceeded")
        if self.config.max_unhedged_notional > 100.0:
            reasons.append("unhedged_notional_cap_exceeded")
        if self.config.max_unknown_commands != 0:
            reasons.append("unknown_command_limit_must_be_zero")
        self._decision = CanaryDecision(not reasons, tuple(reasons), self.config.canary_id)
        return self._decision

    @property
    def decision(self) -> CanaryDecision:
        return self._decision

    def require_armed(self) -> None:
        if not self._decision.armed:
            raise PermissionError("controlled-live canary is not armed: " + ",".join(self._decision.reasons))

    def require_order_budget(self, order_notional: float, residual_notional: float) -> None:
        self.require_armed()
        if order_notional > self.config.max_order_notional:
            raise PermissionError("controlled-live order exceeds max_order_notional")
        if residual_notional > self.config.max_unhedged_notional:
            raise PermissionError("controlled-live residual exceeds max_unhedged_notional")
