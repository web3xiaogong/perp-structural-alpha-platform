# Failure modes and fail-closed actions

| Failure | Required action |
|---|---|
| Fair stale, contributor missing, dispersion too high | `QUOTE_OFF`, `NO_NEW_RISK` |
| Sequence gap or private stream disconnect | mark source unhealthy; reconcile before quoting |
| Maker partial/full fill | persist fill; create hedge intent before dispatch |
| Hedge timeout or ambiguous response | `UNKNOWN`; query/reconcile, never blind retry |
| Duplicate fill | unique `(venue, venue_trade_id)` prevents second hedge |
| Position mismatch | `RECONCILING`; no quote |
| Unhedged age/notional limit | freeze maker and escalate hedge/unwind |
| Database/replay failure | global circuit halt |

