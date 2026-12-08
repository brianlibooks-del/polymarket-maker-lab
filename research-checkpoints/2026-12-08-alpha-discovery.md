# Polymarket alpha discovery checkpoint — 2026-12-08

Live trading remains off. No order was posted.

## Current research state

- The independent OFI proposal is recorded in the local precommit at `research_platform/cycles/20261208_cancel_aware_ofi/PRECOMMIT.md` (SHA-256 `bff3b7847b786187290facd2b9cdb0b03bc48a25c227457631262da62196987e`). Adversarial review required stricter fills: assume queue joins behind all displayed size; only confirmed executions reduce queue-ahead; include measured end-to-end latency. This is a hypothesis, with no market prices/books queried.
- A second candidate, cross-platform parity with exact settlement identity, is precommitted locally at `research_platform/cycles/20261208_cross_platform_settlement_parity/PRECOMMIT.md` (SHA-256 `c5ffad1ad0cc96ddba7e5f1c93550270c4e8cc145e0f9eea975cbf501d292178`). Public metadata requests to Polymarket Gamma and Kalshi were reset before HTTP responses; no contracts/books/prices were obtained. No pair has been found.
- An exploratory uncertainty rerun for a previously frozen H FAK shadow produced 5,000 hour-cluster bootstrap replications over 12 active hourly blocks spanning 2026-10-28 13:07Z to 2026-10-29 00:37Z, 112 decision cycles, and 65 buy signals. All nine 300-second payout-delay scenario intervals cross zero. Fast 0.25–1.0 second scenarios with 1–2 cent limit offsets show only $0.058–$0.093 estimated EV per signal, while the 2-second 1–2 cent cases are negative. Do not promote: this is a short historical screen with L2-based fill assumptions, not the deployed entry path, and the uncertainty is broad.
  - Local result: `research_platform/cycles/20261208_quick_diagnostics/confirmed_H_net_ev_uncertainty_5000.json` (SHA-256 `cd07c6e202bf02c759ae0b7b062c9bad0c4997234a29da71765dd94e59048ba7`)
  - Local interpretation/corrections: `research_platform/cycles/20261208_quick_diagnostics/REPORT.md` (SHA-256 `5d3ea8b486d1a451e5f44398d3cad33f5721d6ddf3ab3ed67fba9862cbd3d518`). The legacy analyzer's static text incorrectly describes one UTC date/seven clusters; the actual run spans two dates and resamples 12 decision-hour blocks.

## Integrity and scope

A broad local registry output was truncated and quarantined in `research_platform/HOLDOUT_SCOPE_NOTE_20261118.md`. It is not used for candidate selection, novelty, tuning, scoring, or validation. The frozen V8 and all original capture/holdout files remain untouched. None of these results establishes a profitable, executable strategy.

## Next actions

1. Restore public read-only API connectivity and run the cross-platform metadata/rules screen without using prices to select contract pairs.
2. Use a new prospective cohort for any H or OFI follow-up; include arrival latency, conservative queue behavior, fees, and one-leg/unfilled exposure.
3. Continue generating distinct candidates and adversarially review any positive result.
