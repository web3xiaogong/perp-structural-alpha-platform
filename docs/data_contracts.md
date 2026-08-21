# Data contracts

`MarketSnapshot` preserves `ts_exchange`, `ts_receive`, `sequence`, BBO quantities, mark/index, funding fields and `SourceHealth`. Missing data remains `None` and carries a reason.

`FairPrice` includes contributor inclusion/exclusion, robust dispersion, confidence, version and a `trusted` gate. `AlphaOpportunity` is not an order and always carries separate `ev_without_reward_bps` and `ev_with_reward_bps`.

`FillReceipt` is the only input allowed to create a `HedgeIntent`. `HedgeReceipt` records attempt status, partial quantity, venue IDs, timestamps and unknown outcomes. Realized PnL must be traceable from maker fill, hedge fill(s), fees, markout and residual loss.

