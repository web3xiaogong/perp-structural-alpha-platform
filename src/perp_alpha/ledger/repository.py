from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import asdict
from pathlib import Path
from typing import Any

from perp_alpha.domain.models import FillReceipt, HedgeIntent, HedgeReceipt, OrderIntent, RiskDecision
from perp_alpha.domain.ids import new_id
from .schema import SCHEMA


class LedgerRepository:
    """Single-writer SQLite ledger. Each side-effect has an intent row first."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        with self._db:
            self._db.executescript(SCHEMA)

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def record_risk_decision(self, decision: RiskDecision, created_at: int) -> None:
        with self._lock, self._db:
            self._db.execute("INSERT OR REPLACE INTO risk_decisions VALUES (?, ?, ?)", (decision.risk_decision_id, json.dumps(asdict(decision)), created_at))

    def insert_order_intent(self, intent: OrderIntent, status: str = "PENDING") -> None:
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO order_intents (intent_id, strategy_id, causal_parent_id, venue, symbol, side, quantity, limit_price, post_only, reduce_only, client_order_id, status, created_at, expires_at, policy_version, risk_decision_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (intent.intent_id, intent.strategy_id, intent.causal_parent_id, intent.venue.value, intent.symbol, intent.side, intent.quantity, intent.limit_price, int(intent.post_only), int(intent.reduce_only), intent.client_order_id, status, intent.created_at, intent.expires_at, intent.policy_version, intent.risk_decision_id),
            )

    def insert_order_attempt(self, intent_id: str, command: str, attempt: int, status: str, response: Any, created_at: int) -> str:
        attempt_id = new_id("attempt")
        with self._lock, self._db:
            self._db.execute("INSERT INTO order_attempts VALUES (?, ?, ?, ?, ?, ?, ?)", (attempt_id, intent_id, attempt, command, status, json.dumps(response, default=str), created_at))
        return attempt_id

    def update_order_status(self, intent_id: str, status: str) -> None:
        with self._lock, self._db:
            self._db.execute("UPDATE order_intents SET status=? WHERE intent_id=?", (status, intent_id))

    def record_fill(self, fill: FillReceipt) -> bool:
        with self._lock, self._db:
            try:
                self._db.execute(
                    "INSERT INTO fills VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (fill.fill_id, fill.venue.value, fill.venue_trade_id, fill.order_id, fill.client_order_id, fill.symbol, fill.side, fill.price, fill.quantity, fill.fee, fill.ts_exchange, fill.ts_receive, fill.maker_taker, fill.raw_receipt_hash, int(fill.provisional)),
                )
                return True
            except sqlite3.IntegrityError:
                return False

    def insert_hedge_intent(self, intent: HedgeIntent, status: str = "PENDING") -> bool:
        with self._lock, self._db:
            try:
                self._db.execute(
                    "INSERT INTO hedge_intents VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (intent.hedge_intent_id, intent.parent_fill_id, intent.parent_venue_trade_id, intent.symbol, intent.hedge_venue.value, intent.side, intent.quantity, intent.urgency, intent.max_slippage_bps, intent.deadline, intent.retry_budget, status, intent.created_at),
                )
                return True
            except sqlite3.IntegrityError:
                return False

    def insert_hedge_attempt(self, hedge_intent_id: str, attempt: int, client_order_id: str, status: str, response: Any, created_at: int) -> str:
        attempt_id = new_id("hedge_attempt")
        with self._lock, self._db:
            self._db.execute("INSERT INTO hedge_attempts VALUES (?, ?, ?, ?, ?, ?, ?)", (attempt_id, hedge_intent_id, attempt, client_order_id, status, json.dumps(response, default=str), created_at))
        return attempt_id

    def record_hedge_receipt(self, attempt_id: str, receipt: HedgeReceipt) -> None:
        with self._lock, self._db:
            self._db.execute(
                "INSERT OR REPLACE INTO hedge_receipts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (attempt_id, receipt.venue_order_id, receipt.venue_trade_id, receipt.requested_qty, receipt.filled_qty, receipt.avg_price, receipt.fee, receipt.status.value, receipt.ts_submit, receipt.ts_ack, receipt.ts_fill, receipt.reason),
            )
            self._db.execute("UPDATE hedge_intents SET status=? WHERE hedge_intent_id=?", (receipt.status.value, receipt.hedge_intent_id))

    def record_position_snapshot(self, venue: str, symbol: str, quantity: float | None, ts_receive: int, raw: dict[str, Any]) -> None:
        with self._lock, self._db:
            self._db.execute("INSERT INTO position_snapshots VALUES (?, ?, ?, ?, ?, ?)", (new_id("pos"), venue, symbol, quantity, ts_receive, json.dumps(raw, default=str)))

    def record_reconciliation(self, venue: str, symbol: str | None, status: str, detail: dict[str, Any], created_at: int) -> None:
        with self._lock, self._db:
            self._db.execute("INSERT INTO reconciliation_events VALUES (?, ?, ?, ?, ?, ?)", (new_id("recon"), venue, symbol, status, json.dumps(detail, default=str), created_at))

    def record_health(self, source: str, status: str, detail: dict[str, Any], created_at: int) -> None:
        with self._lock, self._db:
            self._db.execute("INSERT INTO health_events VALUES (?, ?, ?, ?, ?)", (new_id("health"), source, status, json.dumps(detail, default=str), created_at))

    def unresolved_hedges(self) -> list[sqlite3.Row]:
        with self._lock:
            return list(self._db.execute("SELECT * FROM hedge_intents WHERE status IN ('PENDING','UNKNOWN','PARTIAL')").fetchall())

    def fills(self) -> list[sqlite3.Row]:
        with self._lock:
            return list(self._db.execute("SELECT * FROM fills ORDER BY ts_receive").fetchall())

    def counts(self) -> dict[str, int]:
        with self._lock:
            tables = ("order_intents", "fills", "hedge_intents", "hedge_receipts", "reconciliation_events", "health_events")
            return {table: int(self._db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]) for table in tables}

    def replay_state(self) -> dict[str, Any]:
        return {"counts": self.counts(), "unresolved_hedges": [dict(row) for row in self.unresolved_hedges()]}
