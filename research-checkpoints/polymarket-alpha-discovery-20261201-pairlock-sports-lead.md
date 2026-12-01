# Research checkpoint — pair-lock capture and new sports lead — 2026-12-01

No quotes, prices, or strategy P&L from the ongoing BTC pair-lock or deep-book captures were inspected for this checkpoint. No orders or account endpoints were used.

## Pair-lock capture status at 03:27:35 UTC

- The public-feed collector was running and fresh: last message and status update were both 03:27:35 UTC.
- 59 market records were present: 50 mapped, 9 unavailable/missing, out of 60 scheduled five-minute starts. The capture recorded 6.93 million event rows, 254 feed errors, and 26 connection intervals, 24 of which had recorded errors.
- The collector had submitted zero orders and used zero account endpoints. Preserve the full raw capture through the 03:35 UTC window.
- The frozen amendment records receive-clock limitations and says gaps make affected events unavailable. A separate protocol gap: no per-market fee or fee-enabled metadata was captured for the 50 mapped markets, although the amendment requires it for net economics. After completion, a descriptive five-share displayed-depth and pre-fee complement diagnostic may be possible for sufficiently covered markets; this dataset cannot establish net returns or actual fills. Do not substitute the generic Crypto fee rate for missing market-specific metadata.
- Do not call positive displayed-book depth a fill or locked profit. Any lead would require a separate instrumented forward paper test with market-specific fees, monotonic arrival timing, partial fills, and one-leg exposure.

## Deep-book withdrawal

The separate forward capture has large receive-data gaps, including untagged errors. Its frozen completeness rule blocks a full-window strategy score. Preserve the capture and stop at feed feasibility; no P&L was inspected or inferred.

## New strategy lead: sportsbook consensus moves

A scout reviewed the existing local OddsGap sample without accessing Polymarket quotes. It contains 40 preliminary game groups with paired home/away odds; only 6 meet a minimal three-book/two-snapshot coverage check in the final 15 minutes and 9 in the final hour. Grouping and joins still need audit. This is a prospective test lead, not evidence of an edge, and the local Polymarket archive does not overlap the OddsGap sample. If pursued, test a frozen 60-minute-or-longer pregame consensus move prospectively with exact event joins, direct Polymarket asks/depth/fees, one entry per game, and no-fill outcomes retained.

## Constraints

- Existing $3 pilot loss halt remains in force; live orders stay off.
- Preserve V8, protected holdouts, all raw capture data, and contamination quarantines.
- No Discord exporter tool is currently available in this session.
