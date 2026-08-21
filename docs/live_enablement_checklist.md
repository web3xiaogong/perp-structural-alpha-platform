# Live enablement checklist (future only)

This is a checklist, not an authorization:

- venue account IDs, API permissions, IP restrictions and fee tier verified;
- instrument tick/lot/minimum notional, margin and position mode verified;
- public/private WebSocket contract tests and rate-limit behavior verified;
- dead-man switch/emergency flatten procedure reviewed;
- startup order/fill/position reconciliation and restart recovery passed;
- durable ledger and E-drive health manifests writable;
- controlled-live authorization recorded outside this repository;
- `ENABLE_LIVE_EXECUTION` changed only in a separately reviewed change.

Until all evidence exists, live execution remains disabled.

