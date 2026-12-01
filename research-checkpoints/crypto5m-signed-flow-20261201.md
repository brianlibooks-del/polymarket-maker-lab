# BTC 5-minute signed-flow replay checkpoint — 2026-12-01

## Result

This candidate window is **not scoreable**. The independent Polygon reconciliation found 16,986 target-token `OrdersMatched` logs across the 12 mapped markets (24 tokens); the frozen collector captured 16,258. That leaves 728 missing on-chain events. The collector recorded RPC timeouts, so these missing events have no trustworthy original receive times. Backfilling chain logs cannot restore causal arrival times and would risk lookahead.

No strategy profitability result is claimed. No live orders, account/order endpoints, PMData requests, or private account data were used.

## Integrity checks

- 15 focused unit tests passed.
- All eight Python files compiled.
- The frozen `PRECOMMIT.md` SHA-256 still matches its recorded digest.
- The 15-file code/specification manifest was refreshed and verified.
- Independent chain audit: 12/12 markets mapped, 24 unique target tokens, 16,986 chain logs, 16,258 captured keys, 728 missing keys, zero extras, zero row mismatches, zero mapping mismatches.

## Next step

Treat this window as an infrastructure failure, preserve its raw capture and audit, and repeat the same precommitted design over a new live window only after the collector demonstrates complete chain-log coverage without timeouts. Do not score or promote this window.
