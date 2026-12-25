# Repository porting and reference matrix

**Audit date:** 2026-08-21  
**Scope:** local shallow reference clones plus the existing source audit.  No
third-party source is vendored into this repository.

## Decision

This project is an independent `perp_alpha` implementation.  It is not a fork
of NautilusTrader, Hummingbot, VOOI Funding Bot, or CrossEx.  NautilusTrader is
the intended runtime boundary; the other repositories provide narrowly scoped
behavioral or operational references.

## Local reference pins

The following read-only shallow clones are kept outside this repository under
`%USERPROFILE%\Documents\ChatGPT\_references`:

| Repository | Local reference commit | Decision |
|---|---|---|
| [NautilusTrader](https://github.com/nautechsystems/nautilus_trader) | `2114cf6f761429e0adb5ca9596fcd7b895b16011` | Runtime/adapters to integrate behind a bridge; do not copy the engine |
| [Hummingbot](https://github.com/hummingbot/hummingbot) | `2bfaccc48dd49e71a5b6d9b3011808e127dd00cd` | Port selected XEMM checks and tests as behavior specifications |
| [VOOI Funding Bot](https://github.com/vooi-app/vooi-funding-bot-example) | `c3ceab29e80bb26fd6bde128280cb5da5428f3f1` | Rebuild lifecycle semantics; do not reuse the execution client |
| [CrossEx Boros Terminal](https://github.com/mrenoon/crossex-boros-terminal) | `9c3fe6c673ca954b9c57fc1de0e505fcebc14855` | Rebuild the durable causal ledger ideas; do not reuse venue/business code |

The clones are reference material only and are intentionally not tracked by
the private project repository.

## Module-level treatment

| Capability | Treatment | Implementation owner |
|---|---|---|
| Event bus, clock, cache, portfolio, order lifecycle | Reuse through Nautilus integration | Nautilus runtime |
| Native Lighter/Binance/Hyperliquid adapters | Wrap/integrate after pinned contract tests | Nautilus adapter bridge |
| Extended/Nado/Pacifica/Hibachi | Build custom adapters; SDKs are contract-test aids | This project |
| Effective hedge price and profitability checks | Port selected Hummingbot semantics | `fair`, `features`, `strategy` |
| Fill-triggered hedge and partial-fill accounting | Rebuild with causal receipts | `execution`, `ledger` |
| Funding lifecycle, close priority, cooldown, orphan handling | Rebuild VOOI-inspired state semantics | `funding`, `risk`, `ledger` |
| Intent-before-effect, deterministic client IDs, pending resolution | Rebuild CrossEx-inspired ledger guarantees | `ledger`, `execution` |
| Multi-contributor fair, toxicity, markout | Build from project-specific contracts | `fair`, `analytics` |
| Cross-venue exposure and hedge-risk circuit breaker | Build; cannot be inferred from single-venue risk | `risk` |
| Reward scenarios and admission gates | Build independently from base EV | `rewards`, `admission` |

## Evidence from the Nautilus clone

The pinned Nautilus source contains official Data/Execution adapters for
Binance, Hyperliquid, Lighter, OKX and other venues, plus Rust live-node
examples and reconciliation configuration.  This is enough to justify using
Nautilus as the future runtime boundary, but it does not provide this project's
cross-venue causal hedge coordinator, toxicity labels, or reward-separated
admission logic.

The Lighter examples are integration evidence, not production authorization.
They must be wrapped with this project's fair freshness gate, risk decision,
intent-before-effect ledger, fill-to-hedge linkage, and restart reconciliation.

## What is explicitly not being migrated

- No third-party strategy runtime is copied into `src/perp_alpha`.
- No venue credentials, signer, or private endpoint is imported.
- No synthetic fill is treated as an exchange receipt.
- No adapter is considered live-ready merely because an SDK or HTTP request
  succeeds.

The current repository remains research/shadow-only until real market and
private-fill receipts, cost attribution, reconciliation, and independent OOS
evidence pass the frozen admission gates.

