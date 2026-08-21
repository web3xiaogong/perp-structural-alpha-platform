SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS strategy_decisions (
  decision_id TEXT PRIMARY KEY, strategy_id TEXT NOT NULL, symbol TEXT NOT NULL,
  decision_json TEXT NOT NULL, created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS risk_decisions (
  risk_decision_id TEXT PRIMARY KEY, decision_json TEXT NOT NULL, created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS order_intents (
  intent_id TEXT PRIMARY KEY, strategy_id TEXT NOT NULL, causal_parent_id TEXT,
  venue TEXT NOT NULL, symbol TEXT NOT NULL, side TEXT NOT NULL, quantity REAL NOT NULL,
  limit_price REAL, post_only INTEGER NOT NULL, reduce_only INTEGER NOT NULL,
  client_order_id TEXT NOT NULL, status TEXT NOT NULL, created_at INTEGER NOT NULL,
  expires_at INTEGER, policy_version TEXT NOT NULL, risk_decision_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS order_attempts (
  attempt_id TEXT PRIMARY KEY, intent_id TEXT NOT NULL REFERENCES order_intents(intent_id),
  attempt INTEGER NOT NULL, command TEXT NOT NULL, status TEXT NOT NULL,
  response_json TEXT, created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS fills (
  fill_id TEXT PRIMARY KEY, venue TEXT NOT NULL, venue_trade_id TEXT,
  order_id TEXT NOT NULL, client_order_id TEXT, symbol TEXT NOT NULL, side TEXT NOT NULL,
  price REAL NOT NULL, quantity REAL NOT NULL, fee REAL, ts_exchange INTEGER,
  ts_receive INTEGER NOT NULL, maker_taker TEXT, raw_receipt_hash TEXT NOT NULL,
  provisional INTEGER NOT NULL DEFAULT 0,
  UNIQUE(venue, venue_trade_id)
);
CREATE TABLE IF NOT EXISTS hedge_intents (
  hedge_intent_id TEXT PRIMARY KEY, parent_fill_id TEXT NOT NULL UNIQUE,
  parent_venue_trade_id TEXT, symbol TEXT NOT NULL, hedge_venue TEXT NOT NULL,
  side TEXT NOT NULL, quantity REAL NOT NULL, urgency TEXT NOT NULL,
  max_slippage_bps REAL NOT NULL, deadline INTEGER NOT NULL, retry_budget INTEGER NOT NULL,
  status TEXT NOT NULL, created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS hedge_attempts (
  hedge_attempt_id TEXT PRIMARY KEY, hedge_intent_id TEXT NOT NULL REFERENCES hedge_intents(hedge_intent_id),
  attempt INTEGER NOT NULL, client_order_id TEXT NOT NULL, status TEXT NOT NULL,
  response_json TEXT, created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS hedge_receipts (
  hedge_attempt_id TEXT PRIMARY KEY REFERENCES hedge_attempts(hedge_attempt_id),
  venue_order_id TEXT, venue_trade_id TEXT, requested_qty REAL NOT NULL,
  filled_qty REAL NOT NULL, avg_price REAL, fee REAL, status TEXT NOT NULL,
  ts_submit INTEGER NOT NULL, ts_ack INTEGER, ts_fill INTEGER, reason TEXT
);
CREATE TABLE IF NOT EXISTS position_snapshots (
  snapshot_id TEXT PRIMARY KEY, venue TEXT NOT NULL, symbol TEXT NOT NULL,
  quantity REAL, ts_receive INTEGER NOT NULL, raw_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reconciliation_events (
  event_id TEXT PRIMARY KEY, venue TEXT NOT NULL, symbol TEXT, status TEXT NOT NULL,
  detail_json TEXT NOT NULL, created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS health_events (
  event_id TEXT PRIMARY KEY, source TEXT NOT NULL, status TEXT NOT NULL,
  detail_json TEXT NOT NULL, created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS circuit_events (
  event_id TEXT PRIMARY KEY, scope TEXT NOT NULL, key TEXT NOT NULL,
  reason TEXT NOT NULL, created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS pnl_records (
  cycle_id TEXT PRIMARY KEY, pnl_json TEXT NOT NULL, created_at INTEGER NOT NULL
);
"""

