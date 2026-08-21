# Implementation architecture

The causal path is:

```text
venue events -> normalizer -> MarketSnapshot -> FairPrice/FeatureSnapshot
-> AlphaOpportunity/QuoteDecision -> RiskDecision
-> OrderIntent -> FillReceipt -> HedgeIntent -> HedgeReceipt
-> residual exposure -> markout -> PnL attribution -> admission evidence
```

Public collectors append raw and normalized receipts under the E-drive data
lake. `NautilusSequenceStreamSource` consumes an injected pinned Nautilus
public event stream and preserves venue sequence plus reconnect session ids.
`MarketReplay.run_many()` applies one Lighter/Binance/Hyperliquid panel gate;
malformed records, in-session sequence gaps, unknown sequence health and
missing venues remain visible and block the replay gate. REST BBO sources are
observation-only and intentionally remain `UNKNOWN` for sequence health.

`ContinuousResearchCollector` is the bounded writer for the research lake. It
partitions raw and normalized `bbo`, `l2`, `trades`, `mark_index`, `funding`,
`open_interest`, `fees`, and `instrument_metadata` observations by venue and
UTC date, and emits a manifest with counts, failures, gaps, unknown health,
and missing datasets. It does not backfill, zero-fill, or start an unbounded
process.

`NautilusContinuousRuntime` is the native public-data injection layer. It
builds one `LiveNode` with the Lighter, Binance USD-M, and Hyperliquid data
factories, enables sequence validation/buffering, subscribes to supported
instrument streams, and forwards actor callbacks into the collector. A
thread-safe `LiveNodeHandle.stop()` bounds the window; no execution client is
added and no orders are submitted. Binance fee/metadata is forced through an
explicit instrument request, Binance OI is received through the public
historical custom-data callback, and Hyperliquid OI through its custom-data
stream. Because the pinned Lighter adapter has no OI event, a public
`orderBookDetails?filter=perp` poller is run as a labelled sidecar and stores
the raw response. Its quality report distinguishes coverage, fee, funding,
metadata, open-interest, sequence-gap, and source-key failures. Adapter-native
sequence semantics stay in Nautilus; the collector preserves IDs without
inventing consecutive-counter gaps for batch/update streams.

`collect-nautilus-windows` runs sequential bounded sessions under one slug;
`verify-continuous` then validates retained manifests, quality reports, E-drive
path confinement, UTC partitions, source coverage and normalized replay. The
report separates `retention_status` from `replay_status` so a missing artifact
cannot be hidden by a healthy live window.

The strategy layer has no Binance REST, Lighter signer, or Hyperliquid payload knowledge. It consumes domain contracts. Nautilus is the future runtime provider for event bus, clock, cache, portfolio, order lifecycle and single-venue reconciliation; the custom modules here cover only cross-venue semantics.

Phase 1 is BTC-PERP only: Binance and Hyperliquid are fair contributors, Lighter is maker, and Binance is primary hedge. `ShadowRuntime` produces quote decisions but has no order side effect.

Execution modes are intentionally separate:

- `RESEARCH` / `SHADOW`: no execution adapter is allowed.
- `PAPER`: deterministic local fills through `PaperExecutionAdapter`.
- `TESTNET`: an explicitly enabled `NautilusExecutionAdapter` must be injected.
- `CONTROLLED_LIVE`: `ControlledLiveCanary` must be armed after pinned-reference,
  adapter, source-health, circuit-breaker and startup-reconciliation checks.
