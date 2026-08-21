# Implementation architecture

The causal path is:

```text
venue events -> normalizer -> MarketSnapshot -> FairPrice/FeatureSnapshot
-> AlphaOpportunity/QuoteDecision -> RiskDecision
-> OrderIntent -> FillReceipt -> HedgeIntent -> HedgeReceipt
-> residual exposure -> markout -> PnL attribution -> admission evidence
```

The strategy layer has no Binance REST, Lighter signer, or Hyperliquid payload knowledge. It consumes domain contracts. Nautilus is the future runtime provider for event bus, clock, cache, portfolio, order lifecycle and single-venue reconciliation; the custom modules here cover only cross-venue semantics.

Phase 1 is BTC-PERP only: Binance and Hyperliquid are fair contributors, Lighter is maker, and Binance is primary hedge. `ShadowRuntime` produces quote decisions but has no order side effect.

