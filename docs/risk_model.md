# Risk model

`RiskGate` rejects stale/untrusted fair, unhealthy local or hedge feeds, position and notional overflow, excessive outstanding orders, unknown commands and tripped circuit breakers. `CircuitBreaker` supports GLOBAL, VENUE, SYMBOL and STRATEGY scopes.

`UnhedgedExposure` is explicit (`maker_filled_qty`, `hedged_qty`, `residual_qty`, `residual_notional`, `age_ms`). It is never coerced to flat or zero. Risk decisions, including rejects, are persisted.

