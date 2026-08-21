# Implementation architecture

The causal path is:

```text
venue events -> normalizer -> MarketSnapshot -> FairPrice/FeatureSnapshot
-> AlphaOpportunity/QuoteDecision -> RiskDecision
-> OrderIntent -> FillReceipt -> HedgeIntent -> HedgeReceipt
-> residual exposure -> markout -> PnL attribution -> admission evidence
```

Public collectors append raw and normalized receipts under the E-drive data
lake. `MarketReplay` replays normalized receipts and emits a health verdict;
malformed records, sequence gaps and missing values remain visible and block
the replay gate.

The strategy layer has no Binance REST, Lighter signer, or Hyperliquid payload knowledge. It consumes domain contracts. Nautilus is the future runtime provider for event bus, clock, cache, portfolio, order lifecycle and single-venue reconciliation; the custom modules here cover only cross-venue semantics.

Phase 1 is BTC-PERP only: Binance and Hyperliquid are fair contributors, Lighter is maker, and Binance is primary hedge. `ShadowRuntime` produces quote decisions but has no order side effect.

Execution modes are intentionally separate:

- `RESEARCH` / `SHADOW`: no execution adapter is allowed.
- `PAPER`: deterministic local fills through `PaperExecutionAdapter`.
- `TESTNET`: an explicitly enabled `NautilusExecutionAdapter` must be injected.
- `CONTROLLED_LIVE`: `ControlledLiveCanary` must be armed after pinned-reference,
  adapter, source-health, circuit-breaker and startup-reconciliation checks.
