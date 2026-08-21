# Durable causal ledger

`LedgerRepository` uses one SQLite writer and WAL. Every side effect has an intent row before the command is dispatched. The schema records strategy/risk decisions, order intents/attempts, fills, hedge intents/attempts/receipts, positions, reconciliation, health, circuit and PnL records.

The fill uniqueness key is `(venue, venue_trade_id)` when a venue trade ID exists. Missing IDs are provisional and are not deduplicated by approximate price/quantity/time. On restart, `replay_state()` exposes unresolved `PENDING`, `PARTIAL` and `UNKNOWN` hedge intents for reconciliation.

The default configured path is under `E:\CryptoResearchDataLake\health\perp_structural_alpha\ledger.sqlite3`.

