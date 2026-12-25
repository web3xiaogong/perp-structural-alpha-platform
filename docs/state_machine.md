# State machine

```text
IDLE -> GUARD_OK -> QUOTE_PENDING -> WORKING
WORKING -> CANCEL_PENDING -> IDLE
WORKING/CANCEL_PENDING -> PARTIAL_FILL/FILLED -> HEDGE_PENDING
HEDGE_PENDING -> HEDGED | UNKNOWN | RISK_HALT
UNKNOWN -> RECONCILE -> IDLE or RISK_HALT
```

`CANCEL_PENDING` does not suppress fills. A fill arriving before cancel acknowledgement creates a durable fill receipt and hedge intent. An unknown hedge submission is reconciled before any retry; blind retries are forbidden.

