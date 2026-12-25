# Phase 1 runbook

## Current offline checks

```powershell
python -m perp_alpha.cli validate-config
python -m perp_alpha.cli run-shadow --config configs/phase1.example.yaml
python -m pytest
```

`run-shadow` produces synthetic quote decisions only. It does not initialize a venue client or submit an order.

## Future staged operation

1. Resolve and verify `CRYPTO_RESEARCH_DATA_ROOT=E:\CryptoResearchDataLake`; inspect health manifests and free space.
2. Add public-data/replay receipts and run Data Gate: sequence continuity, timestamp coverage, instrument/fee/funding metadata.
3. Run Shadow/replay and verify fair confidence, quote-off behavior and markout label contracts.
4. Separately authorize testnet/paper or controlled live only after credentials, venue contract tests, restart recovery and reconciliation are approved.
5. Keep `ENABLE_LIVE_EXECUTION=false` until a separate review explicitly changes the gate.

