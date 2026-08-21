# Implementation Report

**Date:** 2026-08-21  
**Final status:** `RESEARCH_READY / PAPER_READY / CONTROLLED_LIVE_BLOCKED`  
**Runtime mode:** `RESEARCH` / `SHADOW` / deterministic `PAPER`  
**Live execution:** `BLOCKED_BY_DEFAULT`  
**Alpha validation:** `NOT_RUN`

## 1. Gate summary

| Gate | Status | Evidence |
|---|---|---|
| Architecture | PASS | domain → fair/features → policy/risk → ledger → hedge → analytics → admission implemented |
| Domain contracts | PASS | `src/perp_alpha/domain/models.py`, `enums.py`, `ids.py` |
| Fair engine | PASS | Binance + Hyperliquid microprice, freshness weighting, MAD outlier rejection, confidence/trust gate |
| Durable ledger | PASS | SQLite WAL schema and single-writer repository |
| Hedge state machine | PASS | full/duplicate/unknown/cancel-fill race transitions |
| Risk gate | PASS | stale fair, feed health, position/notional, unknown command and circuit checks |
| Restart recovery | PASS | unresolved hedge survives close/reopen and is exposed by `replay_state()` |
| Markout/PnL attribution | PASS | positive adverse markout sign and base/reward-separated attribution |
| Shadow runtime | READY | fixture evaluation produces synthetic quote with `orders_submitted=false` |
| Public receipt collector | PASS | Binance/Hyperliquid public BBO sources plus E-drive bronze/normalized/health writes |
| Replay/health | PASS | normalized receipt replay reports malformed records, sequence gaps, unknown sequence health and session-aware reconnects |
| Sequence-bearing public stream | READY | injected pinned Nautilus stream source, Lighter/Binance/Hyperliquid event parsers, reconnect/session provenance |
| Continuous research dataset | READY | bounded multi-dataset supervisor for BBO/L2/trades/mark-index/funding/OI/fees/metadata with E-drive manifests |
| Multi-window retention/replay | PASS | 3 sequential 10 s native windows, 3 manifests/quality reports, 24 normalized partitions and 6,296 records replayed with zero malformed/path/timestamp/source/sequence failures |
| Native Nautilus public runtime | PASS (bounded window) | actual Lighter/Binance/Hyperliquid factories inject callbacks; Binance fee/metadata and OI callbacks arrive, Hyperliquid OI arrives as custom data, and Lighter OI is explicitly sourced from the public `orderBookDetails` sidecar |
| Pinned Nautilus bridge | PASS | commit inspection, event mapping, report mapping and fail-closed submit seam |
| Paper runtime | PASS | deterministic maker/hedge adapters with causal ledger receipts |
| Testnet seam | READY | `NautilusExecutionAdapter` + explicit `TESTNET` config gate; client injection remains required |
| Controlled-live canary gate | BLOCKED | requires pinned reference, adapter, health, breaker and startup reconciliation |
| Unit tests | PASS | 36 unit tests |
| Integration/recovery tests | PASS | 3 integration tests |
| Lint | PASS | `python -m ruff check src tests` |
| Type check | PASS | `python -m mypy src tests` |
| Live execution | BLOCKED | no private client, no network execution adapter, hard gate rejects live mode |
| Alpha validation | NOT_RUN | no real fill/hedge/PIT evidence exists |

## 2. Implemented modules

- `src/perp_alpha/domain/`: enums, canonical IDs and typed `MarketSnapshot`, `FairPrice`, `AlphaOpportunity`, `OrderIntent`, `FillReceipt`, `HedgeIntent`, `HedgeReceipt`, `RiskDecision`, health and exposure contracts.
- `src/perp_alpha/market_data/`: BTC-PERP canonical mapping, timestamp/sequence-preserving normalizer, public BBO collectors, sequence-bearing Nautilus stream source, Lighter/Binance/Hyperliquid parsers, native `LiveNode` callback runtime, continuous multi-dataset writer, append-only receipts, replay and health reports.
- `src/perp_alpha/fair/engine.py`: executable microprice, freshness/depth/spread weighting, median/MAD outlier rejection, contributor dispersion and confidence.
- `src/perp_alpha/features/engine.py`: deterministic velocity, imbalance, microprice deviation, CVD, volatility and lag observations. No ML.
- `src/perp_alpha/strategy/maker/`: one-sided BID_ONLY/ASK_ONLY/NONE policy and explicit quote lifecycle including cancel/fill race.
- `src/perp_alpha/risk/`: fail-closed cross-venue gate, limits and GLOBAL/VENUE/SYMBOL/STRATEGY circuit breaker.
- `src/perp_alpha/ledger/`: WAL SQLite schema, intent-before-effect writes, fill/hedge deduplication and restart replay.
- `src/perp_alpha/execution/`: adapter protocol, paper adapter, pinned Nautilus execution wrapper, causal coordinator, deterministic client IDs, canary gate and reconciliation service.
- `src/perp_alpha/analytics/`: positive-adverse markout convention and `EV_without_reward`/`EV_with_reward` PnL attribution.
- `src/perp_alpha/funding/`, `rewards/`: observe-only funding normalization/scanner and independent bear/base/bull reward scenarios.
- `src/perp_alpha/runtime/`: real-contract-compatible shadow path and deterministic paper path.
- `src/perp_alpha/admission.py`: evidence stages; paper, controlled-live and economic admission are hard-blocked.
- `src/perp_alpha/adapters/`: explicit venue capability registry, pinned Nautilus bridge, event/report translation and execution wrapper; Extended/Nado/Pacifica/Hibachi remain custom-adapter placeholders.
- `src/perp_alpha/cli.py`: `validate-config`, `run-shadow`, `collect-public`, `collect-continuous`, `collect-nautilus`, `nautilus-runtime-status`, `replay-health`, `run-paper`, `nautilus-status`, `canary-status`, `inspect-ledger`, `admission-status`.

## 3. Reused Nautilus boundary

This repository does not reimplement Nautilus event bus, clock, cache, portfolio, order lifecycle, native Lighter/Binance/Hyperliquid adapters or single-venue reconciliation. `PinnedNautilusBridge`, `NautilusSequenceStreamSource`, `NautilusContinuousRuntime` and `NautilusExecutionAdapter` define the pinned integration boundary. The native runtime now injects actual public data clients; an execution client remains separately required for testnet/live. Strategy code depends only on domain objects and never on venue REST/WS payloads. Every reconnect receives a new session id; sequence continuity is checked only within a session, while the disconnect itself remains a blocking health event.

## 4. Ledger schema and causal guarantees

`ledger/schema.py` creates strategy/risk decisions, order intents/attempts, fills, hedge intents/attempts/receipts, positions, reconciliation, health, circuit and PnL tables. The coordinator writes the intent before calling an adapter. `(venue, venue_trade_id)` deduplication prevents a duplicate fill from creating a second hedge. Missing trade IDs are marked provisional. `UNKNOWN` is persisted and never treated as reject; `reconcile_unknown_hedge()` queries before any future retry.

The configured durable path is resolved from `CRYPTO_RESEARCH_DATA_ROOT` and, by default, is:

```text
E:\CryptoResearchDataLake\health\perp_structural_alpha\ledger.sqlite3
```

Fixture receipts and paper ledger smoke tests were written under the resolved
E-drive root; no live private account data or live orders were used.

A bounded native public window also reached all three venues and wrote the
complete eight-dataset panel under the same root. REST BBO remains
observation-only; health-ready sequence validation comes from the pinned
Nautilus data engine, while batch/update IDs are preserved as provenance rather
than checked as consecutive integers by the local tracker.

Latest verification (`perp_structural_alpha_native_blocker_fix_10s_v4`, 10 s):
`health_ready=true`, `coverage_status=PASS`, `fee_status=PASS`,
`funding_status=PASS`, `metadata_status=PASS`, `sequence_gaps=0`,
`unknown_health_records=0`, `missing_datasets=[]`, `missing_sources=[]`, and
all source failures are zero. The run is still `research_only=true` with
`orders_submitted=false`.

## 5. Test evidence

Executed successfully:

```text
python -m ruff check src tests
python -m mypy src tests
python -m pytest
36 passed
python -m compileall -q src tests
python -m perp_alpha.cli validate-config
python -m perp_alpha.cli run-shadow
python -m perp_alpha.cli admission-status
```

The shadow CLI output showed a trusted two-contributor fair, a synthetic `BID_ONLY` decision, and `orders_submitted=false`. This is fixture evidence only; it is not a fill, PnL or exchange-state claim.

## 6. Remaining blockers

- multi-window continuity, retention, and replay evidence beyond the bounded smoke;
- exact pinned-source Windows build (the commit is pinned and the reproducible E-drive build script is present, but this host lacks the MSVC `link.exe` toolchain; the current public smoke uses the same-version wheel);
- separately authorized testnet execution with real reconciliation;
- real maker-fill → hedge-fill receipts, latency, fees, slippage, reconciliation and restart evidence;
- independent OOS `NetMakerEdge_bps` and strategy admission.

## 7. Next phase

The next phase is **DATA PRODUCTION / RESEARCH REPLAY**: repeat bounded native
windows across multiple UTC intervals, verify retention/replay and fee/funding
freshness, and freeze the quality reports before any alpha or execution
admission. Live orders remain out of scope.
