# Polymarket research checkpoint — 2026-12-01

No profitable, executable strategy is established. Live orders remain off; this checkpoint contains no secrets, raw books, live quotes, account data, or holdout payloads.

## Completed screen: BTC 15-minute on-chain taker flow

- Fixed date: 2026-11-09, 96 scheduled markets and 2,880 one-minute-bin/outcome rows. One precommitted 15-minute on-chain bundle (24 PMData quota units) was used with already-hashed YES/NO L2 bundles.
- Adversarial review found and fixed an early-stop bug that could miss receive-time regression after the last requested cutoff. Replay now scans the complete matching-market file, fails closed on timestamp regression/missingness, validates all snapshot levels, and checks top-of-book after valid incremental updates.
- Ten unit tests pass. Precommit, amendment, code, input archive, and result hashes are recorded locally in `research_platform/cycles/20261201_btc15m_onchain_taker_flow_20261109/`.
- Corrected aggregate: 2,414 signals; 1,710 quote states unavailable; 704 available midpoint markouts (29.2% coverage). Independent recomputation gives mean signed markout -0.000259943 price dollars/share (about -0.026¢), with 44.18% positive. The frozen rule says reject this exact screen when mean <= 0, so this is a narrow no-go. This is quote markout only, not fills, fees, or P&L; it does not reject the broader on-chain-flow family.

## Other candidate status

- PMData authentication was checked with a deliberately nonexistent archive: 404 with the local key and 401 without it. No archive was downloaded by that check.
- The precommitted Nov. 8 daily-rain CLI screen remains unscored: exact city rules could not be retrieved, so no L2 files or NWS date-specific reports were downloaded. Search-rendered weather quote/context fields are quarantined.
- A metadata-first Salesforce EPS release-timing lead exists for Dec. 2. Salesforce IR announced Q3 FY2027 results after market close and a 5 p.m. ET webcast. The exact Polymarket rules/public book access remain unverified; incidental page quote/volume/context fields are quarantined. No book capture or order was made.
- A delegated CPI metadata pass loaded protected-window rows before filtering. Its CPI catalog-derived results are quarantined.

## Next actions

1. Generate distinct candidates outside protected inputs and test them under frozen no-order protocols.
2. For the rain and Salesforce leads, proceed only after exact rules and data access gates pass; otherwise record them as unscored/missed.
3. Never place live orders or alter the $3 loss halt without explicit authorization.
