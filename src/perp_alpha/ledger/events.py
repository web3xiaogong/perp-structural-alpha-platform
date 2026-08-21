from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class LedgerEvent:
    event_type: str
    event_id: str
    causal_parent_id: str | None
    payload: dict[str, Any]
    created_at: int

