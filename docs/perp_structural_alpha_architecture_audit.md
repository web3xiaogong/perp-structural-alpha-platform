# Perp DEX 结构性 Alpha：架构与源码审计

**审计日期：** 2026-08-21  
**范围：** 只读源码、文档、示例、近期提交与公开 issue 样本；未连接账户、未启动 collector、未发单。  
**结论状态：** `RESEARCH_ONLY / TRADE_BLOCKED`

## 1. Executive conclusion

**CONDITIONAL GO：可以以 NautilusTrader 为 Phase 1 的交易运行时，但不能把其示例策略、Hummingbot 或 VOOI bot 原样当作 production system。**

最小可验证假设应收缩为：

```text
Lighter BTC/ETH/SOL post-only maker
+ Binance/Hyperliquid external fair
+ Binance one-venue taker hedge
+ durable fill-to-hedge ledger
= net markout-adjusted maker edge
```

这不是 HFT，也不应先建设八个 venue、Kafka、Kubernetes、特征库或 AI。真正的未知数是成交后、已对冲后的净收益，而不是能否成功订阅行情或提交订单。

推荐的主指标为：

```text
NetMakerEdge_bps
= realized maker spread capture
+ realized maker rebate
- realized hedge VWAP + hedge fee
- post-fill fair markout
- local fee / cancellation / adverse-selection cost
- residual-exposure tail loss allocation
```

因此用户提出的 **net markout-adjusted maker edge 是正确的核心指标**；但必须以实际 fill、实际 hedge fill、实际费率和可审计时间戳计算，不能用 BBO、请求 200 或模拟成交替代。

## 2. 已审计的事实证据

审计固定在下列提交（浅克隆最近 30 个提交，读取 README、docs、examples、测试、近期提交及公开 issue 样本）：

| Repository | 审计提交 | 直接源码证据 | 结论 |
|---|---|---|---|
| [NautilusTrader](https://github.com/nautechsystems/nautilus_trader) | `2114cf6`，2026-08-20 | `ADAPTERS.md`、`crates/live`、`crates/execution`、`docs/concepts/reconciliation.md`、`crates/adapters/lighter`、`examples/live/lighter/nvda_composite_mm.py` | 最适合作为运行时核心 |
| [Hummingbot](https://github.com/hummingbot/hummingbot) | `2bfaccc4`，2026-07-30 | `scripts/simple_xemm.py`、`hummingbot/strategy/cross_exchange_market_making/cross_exchange_market_making.py` 及对应测试 | 复用 XEMM 语义，不引入整套运行时 |
| [VOOI Funding Bot](https://github.com/vooi-app/vooi-funding-bot-example) | `c3ceab2`，2026-06-04 | `fundbot/mvp.py`、`docs/STRATEGY.md`、`tests/test_safety.py` | 复用资金费率生命周期语义；不可复用执行器 |
| [CrossEx Boros Terminal](https://github.com/mrenoon/crossex-boros-terminal) | `9c3fe6c`，2026-08-21 | `docs/MAKER-HEDGE.md`、`src/engine/db.ts`、`src/engine/loop.ts`、`docs/REVIEW-FINDINGS.md` | 可借鉴 write-ahead ledger；不作为本系统基础 |

Nautilus 的 adapter 清单已列出 **Binance、Bybit、Hyperliquid、Lighter、OKX** 为 Data/Execution，而没有 Extended、Nado、Pacifica、Hibachi。近期公开 issue 样本 `#4820`（Bybit depth validation）与 `#4817`（OKX client-order-id settings）仍在开放；这证明“native”不是“无需 venue-specific regression tests”。Hummingbot 的公开 `#8413` 还报告了 Hyperliquid funding-rate 显示异常，故 funding normalization 不能信任框架的单一展示字段。

Nautilus 的 Lighter 示例是有价值的接线证据，但不是目标策略：`CompositeMarketMaker` 在 `crates/trading/src/examples/strategies/composite_market_maker/strategy.rs` 根据一个外部 quote residual 与库存同时挂双边 post-only 单；`docs/tutorials/lighter_rwa_composite_mm.md` 明说没有内建 session gate 或 signal-age guard，production 必须另加。Python 示例 `examples/live/lighter/nvda_composite_mm.py` 也明说会直接下真实 post-only 单，且“not intended for production trading”。它**没有 fill 后外部 hedge、toxicity 或 markout 模型**。

VOOI 的 `fundbot/mvp.py` 文件头明确标记 MVP，且列出关键阻塞：POST 5xx 后不按 `clientOrderId` reconciliation、单实例 gate 缺失、crash 于 opener 时可能留下 half-leg、append-only 事件不能 replay recovery。源码又包含后加的 SSE 与 orphan reconciler，因此文件头关于 “SSE not used” 与当前 README/code 已不完全一致；这是文档/源码漂移，不能据 README 宣称其状态机已达 production 级。一次隔离测试尝试还在 collection 阶段因未声明的 `httpx_sse` 依赖失败，故未把其测试覆盖率当作通过证据。

CrossEx 的 `docs/MAKER-HEDGE.md` 有成熟的想法：SQLite 为系统记录、写前保留确定性 client id、单 writer、reconcile loop。可是 `docs/REVIEW-FINDINGS.md` 仍列出 OPENING 阶段 hedge-first gating 较弱、PENDING order 连续 read error 不告警、空风险限额回复 fail-open 等已知洞；且其业务/执行对象是 Boros/Gate，不是小型 Perp DEX 集群。

## 3. Repository ranking and scorecard

分数针对本项目的实际适配度，不包含 star 数；`Production` 的含义是“可作为受控组件”，不是“已证明本策略有收益”。

| Repository | 架构 | 执行正确性 | 状态 | 风险 | 延迟适配 | Adapter 扩展 | 测试 | 文档 | 维护活跃 | Production | Perp fit |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| NautilusTrader | 9 | 8 | 9 | 8 | 8 | 9 | 9 | 9 | 9 | 8 | 9 |
| Hummingbot | 7 | 7 | 6 | 6 | 5 | 7 | 7 | 8 | 6 | 5 | 6 |
| VOOI Funding Bot | 5 | 3 | 4 | 5 | 2 | 2 | 5 | 7 | 4 | 2 | 5 |
| CrossEx Boros Terminal | 7 | 5 | 7 | 6 | 3 | 3 | 7 | 7 | 6 | 4 | 3 |

理由：

- **NautilusTrader**：Rust-native event-driven engine、Data/Execution/Risk/Portfolio/Cache/LiveNode 是同一模型；其 reconciliation 由 `LiveExecutionEngine` 通过 order/fill/position mass status 实施，含 report 去重、缺失 fill 推断、position 对齐和无法表达 commission 时启动 fail-closed。Lighter execution adapter 直接处理签名 WebSocket、nonce、account streams、pending send transaction 和重连后 reconciliation。它是组件能力最完整的一项，但策略层仍须实现本项目的因果 hedge coordinator。
- **Hummingbot**：`CrossExchangeMarketMakingStrategy.check_and_hedge_orders`、`calculate_effective_hedging_price`、`check_if_still_profitable`、`handle_unfilled_taker_order` 与 `did_fill_order` 具体实现了有效 hedge price、profitability/balance gate、order refresh、partial fill 追踪、taker failure 重试和以 `exchange_trade_id` 去重；`scripts/simple_xemm.py` 的 `on_tick`/`did_fill_order` 是更小的策略参考。这些是很好的行为规格；但其 Python clock/task runtime、通用 connector 抽象与本项目要求的多源微观结构时间戳/故障域不应进入关键路径。
- **VOOI**：`make_coid`、`_reconcile_orphaned_legs`、`save_snapshot`、snapshot/NDJSON、资金费率 close priority 与 per-venue margin cap 是可读的执行语义。它不是通用 cross-venue adapter，也不提供可证明的 exactly-once effect，且限定交易 venue 集合；不能成为 engine。
- **CrossEx**：持久化 pair/order 状态、`insertPendingOrder` 的事务性 write-ahead reservation 和确定性 client text 值得借鉴。Boros 专用模型和其已列风险令其不适合复用为核心。

## 4. Recommended stack

| 层 | Phase 1 选择 | 边界 |
|---|---|---|
| 运行时 / 消息路由 | NautilusTrader `LiveNode`，优先 Rust hot path | 复用其 event bus、cache、portfolio、order lifecycle、adapter routing |
| 行情 | Nautilus native Binance + Hyperliquid + Lighter feeds；每个事件保留 exchange/receive timestamp | 只将规范化事件送入 fair；不可把 REST polling 当 critical path |
| 报价 / 对冲 | Lighter native execution + Binance native execution；HL 初期为 fair contributor/备用 hedge | fill-to-hedge coordinator 是自建策略模块 |
| 风控 / 对账 | Nautilus risk + execution reconciliation，外加自建 cross-venue exposure/hedge-risk gate | Nautilus 解决单 venue order/position 事实；跨 venue 风险不可自动推导 |
| 研究存储 | Parquet + DuckDB；执行事实另存 SQLite append-only ledger | 新采集数据必须在 `E:\CryptoResearchDataLake`，计划路径为 `bronze/perp_structural_alpha/`、`normalized/perp_structural_alpha/`、`gold/perp_structural_alpha/`、`health/perp_structural_alpha/` |
| 监控 | structured JSON logs、health manifest、Prometheus 可后置 | 初版不用 Kafka/K8s；不把 dashboard 当 source of truth |
| Funding scanner | 自建标准化 scanner；参考 VOOI lifecycle | funding receipt 的 `available_at` 和 settlement/frequency 必须保留 |
| Reward model | 自建独立 `RewardModel` | 永不混入 `EV_without_reward` |

Python 应承担 research、离线标签、报表和非关键管理控制面。对报价、fill 处理、hedge dispatch，使用 Rust strategy/actor 或把 Python callback 严格从 hot path 移除；不要假设 PyO3 让 Python strategy 获得 Rust 的端到端延迟特性。Rust/Tokio 的 adapter 并发与 Python async runtime 不应同时拥有同一订单状态。

## 5. Nautilus deep audit

### 是否可作为 production core

**Q1：CONDITIONAL。** 对 Lighter + Binance/Hyperliquid/OKX/Bybit 这组原生 adapter，Nautilus 是最少重造轮子的 core；对 Extended/Nado/Pacifica/Hibachi，它仍是目标运行时而非现成接入。

可直接复用：

- `DataEngine`、message bus、clock、标准化 `QuoteTick`/book/trade/order/fill 事件、cache、portfolio、order manager、risk checks。
- `LiveExecutionEngine` reconciliation：`generate_order_status_reports`、`generate_fill_reports`、`generate_position_status_reports`。应启用 execution event persistence 和 startup reconciliation；对 open order/position 的 unresolved instrument 或无法表示的 commission，保持启动失败而非猜测。
- Lighter execution adapter 的 authenticated account order/trade/position streams、nonce/reconnect handling；Lighter 限定测试必须覆盖 create/modify/cancel/post-only 与 private stream reconnect。
- 统一的 strategy identifier、client order id、instrument id、order/fill event 以及 raw venue reports。

必须自建/扩展：

- multi-contributor FairPrice、fair freshness、outlier filtering、latency/reliability weights；
- toxicity feature/markout labels 与 one-sided quote decision；
- fill causally linked to HedgeIntent 的 durable coordinator；
- 跨 venue net exposure、hedge timeout、unknown command outcome、circuit breaker；
- funding-normalization、reward scenario 和 PnL attribution。

**Q2：不进行整体迁移。** 当前工作区没有可审计的“已有交易代码”，故不能认定其语义与 Nautilus 等价。正确路线是把既有策略冻结为行为基线，先写 event/receipt parity tests，然后只迁移 Phase-1 的 Lighter order lifecycle 与 hedge coordinator。若现有代码无法产生 deterministic client ID、venue receipt、idempotent fill ledger、restart reconciliation，则迁移该薄层是必要的；不是把所有业务逻辑搬进 Nautilus。

## 6. Venue adapter matrix

“官方 SDK wrapper”仅表示可作为开发/验证辅助；它不等于可放进 maker 或 hedge 的关键路径。

| Venue | Nautilus 当前状态 | 官方接口事实 | Phase 建议 | 结论 |
|---|---|---|---|---|
| Lighter | Native Data/Execution | 官方 Python/Go SDK；签名 create/cancel/modify、REST/WS | Phase 1 maker | **native** |
| Binance USD-M | Native Data/Execution | 成熟官方 REST/WS | Phase 1 primary hedge/fair | **native** |
| Hyperliquid | Native Data/Execution | 原生 adapter，现阶段先 fair + backup hedge | Phase 1 fair，后续 hedge | **native** |
| OKX | Native Data/Execution | 原生 adapter，含 funding/book 支持 | Phase 2 fair/hedge | **native** |
| Bybit | Native Data/Execution | 原生 adapter，仍需每版本验证 private stream/fees | Phase 2 fair/hedge | **native** |
| Extended | 无 native | 官方异步 API、Python SDK、public/private WS；下单先返回 order ID，必须跟踪 private order stream | Phase 2 后 | **custom Nautilus adapter；SDK 只用于 contract tests** |
| Nado | 无 native | 官方 REST/WS/subscription/indexer/trigger API；官方 Rust/Python SDK | Phase 2 后 | **custom adapter，Rust SDK 可缩短实现** |
| Pacifica | 无 native | 官方 REST/WS 文档可用，CCXT 也已有薄封装 | 数据健康审计后再排期 | **custom adapter；CCXT 只用于 metadata/scanner** |
| Hibachi | 无 native | 官方 Python SDK、REST API、CCXT 集成 | 数据健康审计后再排期 | **custom adapter；SDK wrapper 限控制面** |

官方入口：Lighter [API/SDK](https://apidocs.lighter.xyz/docs/get-started)、Extended [API](https://api.docs.extended.exchange/)、Nado [API](https://docs.nado.xyz/developer-resources/api) / [Rust SDK](https://github.com/nadohq/nado-rust-sdk)、Pacifica [API](https://pacifica.gitbook.io/docs/api-documentation/api/rest-api/markets/get-market-info)、Hibachi [developer tools](https://docs.hibachi.xyz/hibachi-docs/api-and-developer-tools)。SDK 与 API 版本会变动，接入前必须重新做 contract test。

**Q5：Lighter → Extended → Nado → Pacifica 的工程顺序条件合理，但不是经济优先级。** Lighter 先因为已有 native adapter；Extended/Nado 的官方接口/SDK使其成为下一批 custom adapter 候选。每一站都须先过行情连续性、private-fill 对账、post-only、cancel/modify、rate-limit、funding receipt、capacity gate；不通过即跳过，而不是按名单硬接入。Hibachi 同样应按该 gate 排序。

## 7. Minimal architecture and standard objects

```text
native venue feeds -> Normalizer -> Fair/Feature service -> Maker decision
                                              |                 |
                                              v                 v
                                       Funding/RV scanner   Risk gate
                                                                |
Lighter adapter <---- OrderIntent / durable causal ledger -----+
      fill -> FillReceipt -> HedgeIntent -> Binance adapter -> HedgeReceipt
                         \-> markout/PnL attribution/health manifests
```

将“Market Data Bus、Composite Fair、Opportunity Engine”保留为同一进程的明确模块，而非独立服务。Fair/feature 的当前值可在内存中；订单与风险事实不可只在内存中。

| 边界 | 合并/独立建议 | 状态 |
|---|---|---|
| Normalizer + Fair + feature cache | 同一进程、可用有界内存 cache | 可重建；原始 receipt 单独落盘 |
| Opportunity scoring + quote policy | 同一 strategy/actor，避免跨服务 TTL race | 可重建；写入版本和 decision audit |
| Risk gate | 同进程但作为不能被 strategy 绕过的独立接口 | 持久化 limit/config version、circuit state、批准/拒绝 |
| Order/hedge coordinator | 必须逻辑独立于 quote policy | **必须持久化** intent、client ID、fill→hedge linkage、attempt、unknown outcome |
| Venue adapter / Nautilus reconciliation | 必须独立于策略 | Nautilus cache + venue reports；不能由 strategy 猜测 |
| RewardModel | 与基础策略独立 | 持久化 scenario/source-as-of；不得阻塞核心安全决策 |

| 对象 | 应有字段/归属 |
|---|---|
| `MarketSnapshot` | `venue, canonical_symbol, ts_exchange, ts_receive, seq, bid, ask, bid_qty, ask_qty, mark, index, funding_rate, funding_interval_s, next_funding_ts, oi, source_status`；缺值为 `null` 并携带 reason，不填 0 |
| `FairPrice` | `symbol, price, confidence, contributors[{venue,price,age_ms,weight}], dispersion_bps, ts_event, ts_receive, version` |
| `AlphaOpportunity` | 用户所列 fields 加 `ev_without_reward_bps, ev_with_reward_bps, feature_version, fee_version, expires_at, data_health`；只是一项短寿命建议，不是订单 |
| `OrderIntent` | 复用 Nautilus `Order`/`InstrumentId`/`StrategyId`，另持久化 `intent_id, causal_parent, client_order_id, policy_version, expiry` |
| `HedgeIntent` | `parent_fill_id, parent_venue_trade_id, filled_qty, residual_before, hedge_venue, max_slippage_bps, deadline, retry_budget`；一个填单可对应多次 hedge attempt |
| `RiskDecision` | `approved, reason_code, max_qty, max_notional, fair_age, venue_health, inventory, unhedged_notional, config_version`；拒绝同样要写入 ledger |
| `RewardEstimate` | `venue, epoch, expected_points, bear/base/bull token values, probability, estimated_reward_bps, confidence, source_as_of`；永远与基础 EV 并列显示 |

Nautilus 的 `QuoteTick`、book、`Order`、`OrderFilled`、account/position 和 instrument 对象应复用。上表中的 envelope 解决它不会替系统决定的跨 venue 因果与研究 provenance。

### FairPrice

对每个 contributor，先按 exchange sequence 校验 book，再计算 microprice；以 median/MAD 或 robust z-score 剔除离群值。未被剔除的权重可定义为：

```text
w_i = executable_depth_i
      * freshness_decay(age_i)
      * venue_reliability_i
      / max(spread_bps_i, floor)^2
      * volatility_penalty_i
```

`FairConfidence` 应同时反映 contributor 数、dispersion、最老/最新 age、深度、feed 健康和最近波动。任何关键 contributor stale、少于预设最小贡献者、或 dispersion 超门限时，风险 gate 应取消/不续挂，而不是把平均数继续报价。

### Toxicity / markout

先固定标签定义，且只从 fill 后测量：

```text
signed_adverse_markout_h = side_sign * (fair(t_fill+h) - fill_price) / fill_price * 10_000
h ∈ {100ms, 500ms, 1s, 5s, 30s}
```

训练/规则输入为 external/local velocity、fair deviation、book imbalance、microprice deviation、aggressive volume/CVD、spread/depth、volatility、trade intensity、local lag。第一版只做规则和可解释的 logistic/linear/GBDT offline score；online 先作 observe-only calibration。策略阈值必须按 OOS、资产、方向和会话分层冻结。

## 8. Maker and hedge state machine

```text
IDLE -> GUARD_OK -> QUOTE_PENDING -> WORKING
                                  |       |
                                  |       +-> CANCEL_PENDING
                                  |                |
                                  |                +-> CANCELLED -> IDLE
                                  +-> PARTIAL_FILL / FILLED
                                             |
                                             v
                                      HEDGE_PENDING
                                  /      |        \
                           HEDGED   UNKNOWN     REJECTED/TIMEOUT
                              |        |              |
                           REQUOTE  RECONCILE    RISK_HALT -> UNWIND/ESCALATE
```

`CANCEL_PENDING` 绝不是“不会再成交”；任何在 cancel acknowledgement 前到达的 fill 都必须产生新的 `HedgeIntent`。状态转移使用 `(venue, venue_trade_id)` 唯一键；若 venue 尚未给 trade ID，记录为 provisional，禁止把相似 fill 合并为事实。

| 故障路径 | Adapter | Nautilus | Strategy / durable coordinator | Risk |
|---|---|---|---|---|
| maker fill，hedge reject | 映射拒绝、保留 venue response | 更新本地 order/fill | 原子写 `HEDGE_PENDING`，冻结同向报价，按约束 route/retry | 超时或 slippage 预算用尽则 HALT/unwind |
| partial fill 后 WS 断线 | reconnect、拉 venue reports | reconciliation 还原单 venue order/fill/position | 标为 `UNKNOWN`，不新开风险，按 trade/position re-read 计算应 hedge 数量 | 直到解析前维持 quote-off |
| hedge 已 fill，local fill duplicate | 提供稳定 trade ID 和消息 sequence | cache/reconciliation 去重/告警 | ledger unique constraint 防止第二次 HedgeIntent | duplicate 是数据完整性事件 |
| cancel 后又 fill | 报告 fill 与 cancel 的真实顺序 | 保留 partial fill history | cancel 与 fill 分开处理，fill 必须 hedge | 禁止因“已 cancel”绕过 exposure check |
| REST 与 WS 不一致 | 支持 query/report，标示 history bound | 以 reconciliation 报告对齐 | 暂停该 symbol/venue，记录 discrepancy receipt | 未解析时 fail closed |

**Q6：最大工程风险不是 connector 数量，而是跨 venue 的“未知提交结果 → fill 因果 → hedge effect → restart recovery”链条。** 没有 intent-before-effect、确定性 client ID、私有 fill receipt、dedupe 和 reconciliation，任何很快的 quote 都只是更快累积 half-leg 风险。

## 9. Funding/basis RV architecture

Funding 候选不能直接比较百分比。每一条记录必须标准化并保留：

```text
venue, symbol, funding_rate, funding_interval_s, settlement_ts,
calculation_window, cap, mark/index/premium formula version,
available_at, receipt_ts, maker/taker fees, executable two-leg VWAP
```

扫描器的 `expected_funding_capture` 应根据在目标 holding interval 内的结算次数、方向、已实现 funding receipt 与不确定性计算。公式/结算时间、持仓生效时点未知则是 `UNKNOWN`，不得以 8h rate 除以三或乘八来伪标准化。VOOI 的 close priority、orphan handling、per-exchange cap 与 snapshot 是可借鉴的运行语义；其 `netAPR` 假设、单 API batch 行为和 venue 集合不是本系统的经济或正确性证据。

## 10. Historical data and validation

必须采集/保存的最小事实：

- L2 snapshots/deltas、trades、mark/index、funding 与结算 receipt、OI、liquidation（若 venue 给出）；
- exchange timestamp、local receive timestamp、sequence/gap、subscription/reconnect 事件；
- every order intent/ack/reject/cancel/fill，maker 与 hedge 的 order/trade IDs、fee、position reports；
- instrument/fee/funding formula metadata 的版本化 receipt。

新数据的唯一路径应在已存在且可写的 `E:\CryptoResearchDataLake` 下；启动任何 collector 前需解析 `CRYPTO_RESEARCH_DATA_ROOT`、检查容量和可写性，并在 manifest 报告最终路径。建议的分层为：

```text
bronze/perp_structural_alpha/{venue}/{dataset}/date=YYYY-MM-DD/
normalized/perp_structural_alpha/...
gold/perp_structural_alpha/{markout,fair,funding}/...
health/perp_structural_alpha/{coverage,receipts,manifests}/...
```

可做 historical replay 的是：同步后 fair dispersion、信号可用性、book/flow features、funding/basis receipt、成本敏感性、候选频率和策略失效情景。**不能**仅由历史 L2 确认 queue position、真实 fill probability、cancel latency、private WS loss、adverse selection 或 hedge capacity。后者需要未来经授权的 testnet/paper/shadow 或极小规模受控实盘 observation；本审计没有执行其中任何一种。

**Q7：最大策略风险是把 incentive/subsidy、可见 spread 或同步错误误判为 Alpha，而实际 maker fill 选择性地发生在外部 fair 已移动之后。**

## 11. Build vs reuse matrix

| Module | Reuse | Modify / wrap | Build |
|---|---|---|---|
| Event bus, cache, clock | Nautilus | 配置/持久化策略 |  |
| Order manager & single-venue reconciliation | Nautilus | venue regression contract |  |
| Lighter / Binance / HL / OKX / Bybit | Nautilus native adapters | smoke/reconciliation harness |  |
| Extended / Nado / Pacifica / Hibachi | 官方 SDK/API contract | adapter scaffolding | custom Nautilus adapter |
| XEMM economics | Hummingbot semantics | port selected checks | fill-to-hedge coordinator |
| Funding lifecycle | VOOI semantics |  | normalized scanner/state machine |
| Write-ahead causal ledger | CrossEx design idea |  | SQLite schema + event log |
| Fair engine |  | consume Nautilus data | custom |
| Toxicity/markout |  | Nautilus fill events | custom |
| Cross-venue risk | Nautilus base risk | limits/portfolio hooks | hedge-risk circuit breaker |
| Reward model |  |  | custom |
| Research catalog/health | Nautilus catalog where compatible | E-drive manifests | dataset contracts |

真正需要写的不是通用交易引擎，而是约 6 个薄而关键的模块：normalizer/fair、quote+toxicity policy、causal hedge coordinator、cross-venue risk gate、funding normalizer、markout/PnL attribution。若这些模块不能产生高质量事实，扩展 adapter 数量没有价值。

## 12. Engineering complexity

**整体：High；Phase 1：Medium。** 高的来源不是计算量，而是每个额外 venue 都增加一个签名/nonce、私有流、订单语义、资金公式、延迟分布、故障恢复和对账域。Phase 1 保持中等复杂度的前提是：单进程、三个资产最多、一个 maker、一个主 hedge、一个 durable SQLite ledger、原生 adapters，且拒绝在未通过 gate 前增加 venue。若 custom adapter 与策略模型并行铺开，复杂度会立即超过可验证的 alpha。

## 13. Phase 1 plan and gates

### 最小闭环

1. **Data readiness（不下单）**：BTC、ETH、SOL；Lighter + Binance + Hyperliquid。验证 sequence continuity、exchange/receive timestamp、book/trade coverage、fee 与 instrument metadata receipt。未达到覆盖要求仅报告 `unavailable`，不补零。
2. **Fair/markout observation（不下单）**：冻结 `FairPrice` version、freshness/disperson gate 与 fill-label schema；只产生候选和预期 quote，不声称 fill/EV。
3. **受控 maker/hedge（另行授权才可做）**：仅 Lighter maker、Binance hedge，一币种开始；先通过 native adapter contract tests、restart reconciliation、duplicate/cancel races 与 hedge-failure drills。
4. **OOS attribution**：以真实 receipt 计算分方向、资产、会话的 edge，独立于 reward；再决定是否增加 ETH/SOL、HL hedge 或 Extended。

### Frozen kill / continue gates

在预先冻结的成本、手续费、fair version 和样本计划下，最少累计 **1,000 个完整 maker-fill → hedge terminal cycles**（每资产/方向/会话不得由单一桶主导），并在独立 OOS session 重复。继续需要同时满足：

- `EV_without_reward` 的 OOS 95% confidence lower bound 大于零；reward 只能作为单独情景列；
- 每个 maker fill 有唯一 receipt；maker/hedge quantity 对齐，未解析 exposure 在 session end 为零；
- fair、book、private fill 的缺口/陈旧数据触发 quote-off 且 health manifest 可审计；
- full-cost 数据不能缺费率、funding receipt 或 hedge VWAP；缺任一项即该样本 `unusable`；
- tail 指标（hedge timeout、max residual delta、p99 adverse markout、reconciliation discrepancy）均在事先冻结限额内。

任一以下成立即 **KILL/PIVOT**：

- 足量独立 OOS 样本显示 `spread capture + rebate - hedge cost - adverse selection <= 0`；
- 收益仅在 `EV_with_reward` 为正，`EV_without_reward <= 0`：标为 subsidy farming，不再投资“MM alpha”工程；
- 任何未知/重复/对账失败使持仓事实不可恢复，或 venue data health 无法满足 fail-closed gate；
- funding/basis 的已实现 funding + basis convergence - all entry/exit/tail costs 不为正。

**Q8：若同时建设八家 venue，复杂度显著大于潜在收益；Phase 1 不是。**  
**Q9：只能做一个 MVP 时，做 Lighter BTC 的 one-sided post-only maker + Binance hedge，HL 只作 fair contributor。**  
**Q10：验证一个指标时，验证上述基于真实 receipt 的 NetMakerEdge，而不是 quote spread、fill rate 或 reward points。**

## 14. Direct answers

| 问题 | 判断 |
|---|---|
| Q1 Nautilus 是否主框架 | **CONDITIONAL YES**：限定 native venues 与自建 hedge-risk layer |
| Q2 是否迁移已有代码 | **不整体迁移**；先做 parity/reconciliation 验证，迁移薄执行层 |
| Q3 Hummingbot | **部分复用**：XEMM 行为语义/测试案例，不使用其整体运行时 |
| Q4 VOOI 真正可复用 | deterministic COID、snapshot/NDJSON、orphan reconcile、exit priority、margin/cooldown semantics；不复用 execution code |
| Q5 接入顺序 | **条件合理**，但按每 venue 的 data/execution readiness 重排 |
| Q6 最大工程风险 | 跨 venue 因果、unknown outcome、half-leg recovery |
| Q7 最大策略风险 | toxic fills/incentive 幻觉导致的假正 EV |
| Q8 复杂度是否过高 | 多 venue 现在过高；单 venue Phase 1 可控 |
| Q9 一个 MVP | Lighter maker + Binance hedge + HL fair，BTC 先行 |
| Q10 一个核心指标 | **Yes：net markout-adjusted maker edge**，必须包含 tail/residual allocation |

## 15. Explicit non-claims

- Native adapter、HTTP 200、SDK request accepted、测试通过、BBO、synthetic fill、或理论 rebate 均**不证明**订单成交、对冲成交、账户状态或策略正 EV。
- 本报告不授权 paper/testnet/live trading，不建议保存凭证，也没有对任何账户或交易所执行动作。
- 尚未取得本项目的 L2/fill/funding PIT 数据，故当前结论是技术栈 **CONDITIONAL GO**，不是 Alpha **GO**。
