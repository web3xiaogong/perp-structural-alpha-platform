# Perp Structural Alpha Engine

Current status: **IMPLEMENTATION / RESEARCH**  
Live trading: **DISABLED**  
Alpha: **NOT VALIDATED**  
Data collection: **BOUNDED PUBLIC WINDOWS READY**

The Phase 1 design is intentionally small: NautilusTrader remains the eventual runtime; this repository owns domain contracts, fair/feature research, one-sided quote policy, a fail-closed risk gate, durable causal ledger, hedge state machine, markout/PnL attribution, and admission evidence. Native venue adapters are not reimplemented here.

Repository reuse decisions and local reference pins are documented in
[`docs/repository_porting_matrix.md`](docs/repository_porting_matrix.md).

No module in this repository requests credentials or contacts a private venue. The only execution adapter shipped here is an in-memory fixture. Synthetic quote/fill results are diagnostics and never realized PnL.

```powershell
python -m pip install -e .
python -m perp_alpha.cli validate-config
python -m perp_alpha.cli run-shadow
python -m perp_alpha.cli collect-public --fixture --iterations 2
python -m perp_alpha.cli collect-continuous --fixture --iterations 2
py -3.14 -m perp_alpha.cli nautilus-runtime-status
py -3.14 -m perp_alpha.cli collect-nautilus --window-s 60 --slug perp_structural_alpha_native
python -m perp_alpha.cli replay-health --path <lighter.jsonl> <binance.jsonl> <hyperliquid.jsonl>
python -m perp_alpha.cli run-paper --config configs/paper.example.yaml
python -m pytest
```

To build the pinned Nautilus Python/Rust package explicitly, use the optional
extra (it is not installed by the default research environment):

```powershell
python -m pip install -e ".[nautilus-pinned]"
```

All future market datasets and durable ledger files must resolve under `E:\CryptoResearchDataLake` via `CRYPTO_RESEARCH_DATA_ROOT`; invalid or unwritable roots fail closed.

`nautilus-status`, `replay-health`, and `canary-status` expose the pinned
adapter, receipt replay, and controlled-live gates. Live mode is never enabled
by the default configuration.

For multi-window public collection and retained normalized-record replay:

```powershell
python -m perp_alpha.cli collect-nautilus-windows --window-s 10 --windows 3 --slug perp_structural_alpha_native_windows
python -m perp_alpha.cli verify-continuous --slug perp_structural_alpha_native_windows
```

The verifier checks every manifest and quality report, E-drive path confinement,
UTC date partitions, malformed records, source coverage, and sequence semantics.
It reports `retention_status` and `replay_status` independently.

Sequence-bearing collection uses `NautilusSequenceStreamSource` with an
injected pinned Nautilus public stream. The Lighter, Binance depth, and
Hyperliquid L2 parsers preserve venue sequence fields when present; a missing
sequence remains `UNKNOWN` and blocks health readiness. Reconnects receive a
new session id, so replay does not mistake a legitimate reset for an
in-session gap, while the disconnect itself still blocks that collector run.

`collect-continuous` is the bounded supervisor for the research lake. Its
dataset contract covers `bbo`, `l2`, `trades`, `mark_index`, `funding`,
`open_interest`, `fees`, and `instrument_metadata`; each record preserves
`ts_exchange`, `ts_receive`, `available_at`, sequence provenance, session id,
and the full venue payload. The command requires an injected Nautilus dataset
stream for non-fixture collection and never starts an unbounded process by
itself.

`collect-nautilus` injects the actual public Nautilus data clients for Lighter,
Binance USD-M, and Hyperliquid into that supervisor. It runs a bounded window,
then writes a manifest and conservative coverage/fee/funding/metadata quality
report under the E-drive lake. Binance fee/instrument metadata is requested
explicitly and Binance open interest is handled through its public historical
custom-data callback; Hyperliquid open interest uses its public custom-data
stream. The pinned Lighter adapter exposes mark/index/funding but not an OI
event, so Lighter OI is collected by an explicitly labelled public
`/api/v1/orderBookDetails?filter=perp` sidecar. Its source and raw response are
preserved in the payload; nothing is zero-filled or synthesized.

Native Nautilus `LiveDataEngineConfig(validate_data_sequence=True,
buffer_deltas=True)` owns adapter-specific sequence validation. Batch/update
IDs remain in each record for provenance, while the local health tracker does
not incorrectly treat non-consecutive venue IDs as `previous + 1` counters.
Missing open interest, venue metadata, sequence health, or sources remain
`BLOCKED`. The current Windows smoke uses the same-version
`nautilus-trader==2.0.0rc3` wheel while the pinned source reference is checked
separately by `nautilus-status`.

The exact pinned-source Windows build is reproducible with
`scripts/build_nautilus_pinned_windows.ps1`. It validates commit
`2114cf6f761429e0adb5ca9596fcd7b895b16011` and keeps pip/temp/wheel output under
`E:\CryptoResearchDataLake\_work`. On this host the attempt is currently
blocked because the MSVC `link.exe` toolchain is not installed; the wheel must
not be treated as source-build evidence.
