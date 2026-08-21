"""Perp Structural Alpha Engine.

The package is deliberately research-only.  Live execution is hard-disabled at
the domain boundary and can only be enabled by a future, separately reviewed
implementation.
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

