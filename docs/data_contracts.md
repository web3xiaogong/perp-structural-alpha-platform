# Data contracts

`MarketSnapshot` preserves `ts_exchange`, `ts_receive`, `sequence`, BBO quantities, mark/index, funding fields and `SourceHealth`. Missing data remains `None` and carries a reason.

`DatasetObservation` is the append-only continuous research contract. It
stores `dataset`, venue/symbol, `ts_exchange`, `ts_receive`, optional PIT
`available_at`, `sequence`, `previous_sequence`, `session_id`, an explicit
`sequence_required` flag, and the complete source payload. The initial dataset
catalog is `bbo`, `l2`, `trades`, `mark_index`, `funding`, `open_interest`,
`fees`, and `instrument_metadata`. Raw receipts and normalized records are
partitioned by venue, dataset, and UTC date under the E-drive lake.

Sequence continuity is a gate only for event-stream datasets. Fee and
instrument metadata can be valid snapshots with no sequence, but missing
values remain `UNKNOWN`; no zeros or proxy timestamps are introduced.

`FairPrice` includes contributor inclusion/exclusion, robust dispersion, confidence, version and a `trusted` gate. `AlphaOpportunity` is not an order and always carries separate `ev_without_reward_bps` and `ev_with_reward_bps`.

`FillReceipt` is the only input allowed to create a `HedgeIntent`. `HedgeReceipt` records attempt status, partial quantity, venue IDs, timestamps and unknown outcomes. Realized PnL must be traceable from maker fill, hedge fill(s), fees, markout and residual loss.
