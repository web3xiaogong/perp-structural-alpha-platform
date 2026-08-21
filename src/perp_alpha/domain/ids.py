from __future__ import annotations

import hashlib
import re
import uuid


CANONICAL_BTC_PERP = "BTC-PERP"


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def deterministic_client_order_id(
    strategy_id: str,
    intent_id: str,
    venue: str,
    attempt: int = 0,
) -> str:
    """Stable, compact, alphanumeric ID for uncertain-command reconciliation."""

    material = f"{strategy_id}|{intent_id}|{venue}|{attempt}".encode()
    digest = hashlib.sha256(material).hexdigest()[:20]
    safe = re.sub(r"[^A-Za-z0-9]", "", strategy_id)[:8] or "STRAT"
    return f"{safe}{venue[:3].upper()}{attempt:02d}{digest}"

