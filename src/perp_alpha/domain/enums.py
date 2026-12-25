from __future__ import annotations

from enum import Enum


class Venue(str, Enum):
    LIGHTER = "lighter"
    BINANCE = "binance"
    HYPERLIQUID = "hyperliquid"


class HealthStatus(str, Enum):
    HEALTHY = "HEALTHY"
    STALE = "STALE"
    SEQUENCE_GAP = "SEQUENCE_GAP"
    DISCONNECTED = "DISCONNECTED"
    RECONCILING = "RECONCILING"
    UNKNOWN = "UNKNOWN"


class QuoteSide(str, Enum):
    BID_ONLY = "BID_ONLY"
    ASK_ONLY = "ASK_ONLY"
    BOTH = "BOTH"
    NONE = "NONE"


class ExecutionStatus(str, Enum):
    PENDING = "PENDING"
    SUBMITTED = "SUBMITTED"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    PARTIAL = "PARTIAL"
    FILLED = "FILLED"
    CANCELED = "CANCELED"
    REJECTED = "REJECTED"
    UNKNOWN = "UNKNOWN"
    RECONCILED = "RECONCILED"


class CircuitScope(str, Enum):
    GLOBAL = "GLOBAL"
    VENUE = "VENUE"
    SYMBOL = "SYMBOL"
    STRATEGY = "STRATEGY"


class RuntimeMode(str, Enum):
    RESEARCH = "RESEARCH"
    SHADOW = "SHADOW"
    PAPER = "PAPER"
    TESTNET = "TESTNET"
    CONTROLLED_LIVE = "CONTROLLED_LIVE"

    @property
    def can_submit(self) -> bool:
        return self is RuntimeMode.CONTROLLED_LIVE


class AdmissionStage(str, Enum):
    RESEARCH_ONLY = "RESEARCH_ONLY"
    DATA_READY = "DATA_READY"
    SHADOW_READY = "SHADOW_READY"
    EXECUTION_ENGINEERING_READY = "EXECUTION_ENGINEERING_READY"
    PAPER_READY = "PAPER_READY"
    CONTROLLED_LIVE_READY = "CONTROLLED_LIVE_READY"
    ECONOMICALLY_ADMITTED = "ECONOMICALLY_ADMITTED"

