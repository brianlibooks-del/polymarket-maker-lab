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
- **New source-only lead: Supreme Court oral-argument transcripts.** Hypothesis: transcript-only features from official same-day oral-argument transcripts may improve affirm/reverse probability calibration over issue/justice base rates. SCOTUS provides transcripts from October 2006 and opinions from October 1991; academic work has modeled justice questions. This is source feasibility only: no matching Polymarket contract, exact resolution rule, liquidity, or net edge has been verified. Proposed fast falsifier: freeze transcript-only features and a chronological train/validation split; compare out-of-time Brier score and log loss to a simple issue/justice baseline. Then inspect only contracts whose exact resolution maps cleanly to the model target; exclude mootness, procedural dispositions, split/no-majority decisions, and ambiguous remedies. References: [SCOTUS transcript availability](https://www.supremecourt.gov/oral_arguments/availabilityoforalargumenttranscripts.aspx), [SCOTUS FAQ/archive](https://www.supremecourt.gov/about/faq_documents.aspx), and [Dickinson 2023](https://arxiv.org/abs/2306.05373).

## Next actions

1. Generate distinct candidates outside protected inputs and test them under frozen no-order protocols.
2. For the rain and Salesforce leads, proceed only after exact rules and data access gates pass; otherwise record them as unscored/missed.
3. For the Supreme Court lead, first build a source-only chronological dataset and falsify against a simple base-rate model. Market-specific checks come later and only on cleanly mapped contracts.
4. Never place live orders or alter the $3 loss halt without explicit authorization.

- The existing frozen one-case Supreme Court question-count screen has now been reproduced locally: 71 petitioner-floor versus 37 respondent-floor question-containing Justice turns (ratio 1.919), below its frozen 2:1 signal threshold. It is a no-signal feasibility result, not evidence about transcript-model profitability; the distinct calibrated transcript-model proposal still needs a chronological source-only test. Its pre-existing displayed-book data is not being used here.
- **New source-only lead: FAA space-operations NOTAM / launch timing.** A new site-matched 91.143 notice may precede an elevated launch-attempt rate. Official FAA documentation says historical NOTAM archives can be queried by date and location; NASA has a launch archive, but completeness for attempts/scrubs is unproven. The FAA NOTAM Search page showed only a loading state in this environment and a direct HTTPS fetch returned 403, so no historical records were obtained and no screen was run. First gate: prove reproducible archive retrieval and a primary-source attempt/scrub denominator; stop if either fails. No Polymarket market, quote, order, outcome or holdout was accessed for this lead. References: [FAA NOTAM Search](https://notams.aim.faa.gov/notamSearch/), [FAA guide](https://notams.aim.faa.gov/NOTAM_Search_User_Guide_V3.pdf), [NASA launch archive](https://www.nasa.gov/reference/lsp-primary-launches-archive/).
