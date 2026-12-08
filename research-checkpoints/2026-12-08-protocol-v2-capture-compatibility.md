# Protocol V2 capture compatibility — 2026-12-08

## Finding

The separate clarification-gated NFL forward-capture runner selected outcome IDs only from Gamma `clobTokenIds`. Current Polymarket docs specify that `version` chooses the authoritative field: V1 uses `clobTokenIds`, V2 uses `positionIds`; both may be populated. The bulk books endpoint accepts those selected IDs in `token_id` request entries.

## Change

The separate runner now selects and validates IDs by explicit version and uses the selected pair consistently in book requests and response identity checks. Missing or unsupported versions fail closed before CLOB books. V1 retains its existing frozen fingerprint; V2 uses a separate fingerprint over market rules, version, and `positionIds`, and requires explicit per-market approval. A V1 approval cannot authorize a V2 market.

The original frozen runner, helper module, precommit, manifest, strategy parameters, and sizing are unchanged. No live API, book, account, or order request was made.

## Verification

`python3 -m unittest -v test_capture_runner_clarification_gate.py test_capture_helpers.py test_score_capture.py` — 38 synthetic tests passed. Coverage includes V1 selecting `clobTokenIds` with both ID fields present, V2 selecting `positionIds` with both fields present, V2 approval requirement, and rejection of missing/unsupported versions before any book request.

Local addendum:
`research_platform/cycles/20261118_nfl_underdog_forward_freeze/PROTOCOL_V2_FOLLOWUP_20261208.md`

Frozen runner SHA-256 (unchanged): `e2a2df64fedd24a22c589101330842ffa0caca5a904af69cfe3e01818a34631e`
Separate runner SHA-256: `c096d842dc6a70d36e4a0bb97a0e0169429946917d5216b586a8500bab01ed5f`
Test file SHA-256: `0609fb6a44ec23fd17fa7b9ab7d8355c4840adb99482d111737816368bc6617a`

This fixes one capture compatibility bug only. It does not approve any V2 market, establish that NFL games use V2, show live readiness, or demonstrate profitability. The runner remains inactive until the schedule denominator and exact-rule-map gates are reviewed.

Sources: [Polymarket market details](https://docs.polymarket.com/market-data/market-details#market-outcomes), [Polymarket prices and order books](https://docs.polymarket.com/market-data/prices-order-books#fetch-several-order-books-in-one-request).
