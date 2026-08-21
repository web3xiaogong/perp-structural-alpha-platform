from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from perp_alpha.domain.enums import AdmissionStage


@dataclass(frozen=True)
class GateResult:
    stage: AdmissionStage
    passed: bool
    requirements: tuple[str, ...]
    evidence: dict[str, Any]
    reason: str
    timestamp: int


class AdmissionFramework:
    """Evidence registry only; no stage can authorize live execution."""

    def evaluate(self, stage: AdmissionStage, evidence: dict[str, Any], timestamp: int) -> GateResult:
        requirements = {
            AdmissionStage.RESEARCH_ONLY: ("code_contracts",),
            AdmissionStage.DATA_READY: ("sequence_continuity", "timestamp_coverage", "fees_known", "instrument_metadata"),
            AdmissionStage.SHADOW_READY: ("shadow_replay", "fair_gate", "risk_gate"),
            AdmissionStage.EXECUTION_ENGINEERING_READY: ("idempotent_fills", "restart_recovery", "reconciliation", "fail_closed"),
            AdmissionStage.PAPER_READY: ("paper_authorization",),
            AdmissionStage.CONTROLLED_LIVE_READY: ("live_authorization", "real_maker_fills", "real_hedge_fills"),
            AdmissionStage.ECONOMICALLY_ADMITTED: ("oos_net_edge",),
        }[stage]
        passed = all(bool(evidence.get(requirement)) for requirement in requirements)
        if stage in {AdmissionStage.PAPER_READY, AdmissionStage.CONTROLLED_LIVE_READY, AdmissionStage.ECONOMICALLY_ADMITTED}:
            passed = False
        return GateResult(stage, passed, requirements, evidence, "PASS" if passed else "BLOCKED", timestamp)

