# Live enablement checklist

This is a checklist, not an authorization:

- venue account IDs, API permissions, IP restrictions and fee tier verified;
- instrument tick/lot/minimum notional, margin and position mode verified;
- public/private WebSocket contract tests and rate-limit behavior verified;
- `NautilusExecutionAdapter` is wired to the pinned commit and its response
  mapping is covered by contract tests;
- dead-man switch/emergency flatten procedure reviewed;
- startup order/fill/position reconciliation and restart recovery passed;
- paper run completed with deterministic fill/hedge receipts;
- testnet run completed with no unknown command outcomes;
- durable ledger and E-drive health manifests writable;
- source health is fresh, sequence-continuous and replayable;
- exposure, order-notional, hedge-timeout and daily-loss limits are frozen;
- circuit breaker is clear at startup and trips on unknown or stale state;
- a unique canary ID and controlled-live acknowledgement are recorded;
- controlled-live authorization recorded outside this repository;
- `ENABLE_LIVE_EXECUTION` changed only in a separately reviewed change.

The default configuration remains `RESEARCH` with live execution disabled.
`ControlledLiveCanary` refuses to arm unless every independent check passes;
configuration alone cannot bypass the gate.
