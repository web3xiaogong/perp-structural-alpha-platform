"""Perp Structural Alpha Engine.

The package is default-safe: research, shadow and paper modes have no venue
side effects. Testnet and controlled-live require an explicitly injected
pinned Nautilus adapter plus independent safety gates.
"""

from .domain.enums import (
    AdmissionStage,
    CircuitScope,
    ExecutionStatus,
    HealthStatus,
    QuoteSide,
    RuntimeMode,
    Venue,
)
from .domain.models import (
    AlphaOpportunity,
    FairContributor,
    FairPrice,
    FillReceipt,
    HedgeIntent,
    HedgeReceipt,
    MarketSnapshot,
    OrderIntent,
    QuoteDecision,
    RiskDecision,
    SourceHealth,
)

__all__ = [
    "AdmissionStage",
    "CircuitScope",
    "ExecutionStatus",
    "HealthStatus",
    "QuoteSide",
    "RuntimeMode",
    "Venue",
    "AlphaOpportunity",
    "FairContributor",
    "FairPrice",
    "FillReceipt",
    "HedgeIntent",
    "HedgeReceipt",
    "MarketSnapshot",
    "OrderIntent",
    "QuoteDecision",
    "RiskDecision",
    "SourceHealth",
]
