# Research checkpoint — 2026-12-08

## What changed

- Read the already signed-in Polymarket Discord channels. The Dec. 1 Protocol V2 notice says new crypto/finance/commodities/weather markets use V2 from Dec. 1 and major sports future games from Dec. 2; V1 markets remain V1. Integrators must route by the market's version and preserve both paths. Discord message: 1577388207576719562.
- The Dec. 3 LFMP notice applies to new V2 soccer, tennis and esports markets from Dec. 14; exact start/void details were still forthcoming in the visible post. Discord message: 1578179305379471511.
- The public `GET /market-clarifications` endpoint exposes clarification content, `clearBook`, state and timestamps. Treat a clarification as an operational rules/reconciliation gate, not an alpha signal. Discord message: 1574923666523693116.
- The visible `#status-alerts` history ended with completed CLOB/WebSocket maintenance on Nov. 27. No strategy signal or current incident was visible there.
- Community discussion about WebSocket delay and trading performance was anecdotal and contradictory. No Discord post reviewed provided auditable fills, fees, or net PnL.

## Candidate screen

- **BTC TWAP60 favorite-offset maker:** local exploratory screen showed +$1.90 across 18 hypothetical fills; the 0.25-second sensitivity was -$0.56 and day blocks were mixed. This is same-archive proxy evidence, not OOS or realized fills. Do not promote.
- **NFL underdog below 25¢:** a forward capture runner copy now fails closed on clarification lookup and routes outcome IDs by explicit Protocol version. The synthetic runner/helper/scorer suite passed 38 tests. This verifies code paths only, not game-market mapping, live data, fills, or strategy returns. The frozen runner and precommit remain unchanged.
- **TSA checkpoint-volume lag:** a price-blind scan found 0 exact matching contracts in 314,123 archived metadata rows. No historical test is possible on that archive; a metadata-only current-catalog check would be needed before a separately frozen prospective observation.
- **Signed-flow capture repair:** an offline durability prototype passed 20 synthetic cursor/durability tests. It is not wired to RPC, the production collector, metadata checks, or scoring; the failed Dec. 1 capture remains untouched.

## Decision

No candidate currently has credible executable net-profit evidence. Continue discovery and forward no-order capture where the frozen rules and source gates are satisfied. Preserve V8, all holdouts, original captures, and the prior $3 live-loss halt. Live orders remain unauthorized without a separate explicit instruction.

## Evidence limits

Discord posts and synthetic tests establish platform changes and code behavior only. They do not establish strategy profitability, current remote account inventory, or live-engine readiness.


## Follow-up screen — 2026-12-08

- The paginated public Gamma search for `TSA checkpoint travel passenger` returned 27 matches in six pages. A rules/status allowlist found 0 with `active=true`, `closed=false`, and `acceptingOrders=true`. The candidate remains parked; the query is bounded and does not prove no differently worded TSA listing exists.
- A separate `TSA passengers December 2026` search returned 19 results. Inspecting their dates/rules showed the matching Dec. 2025 events (some closing in early 2026); stale API `active=true` flags coexisted with `closed=true`. Do not treat these as current markets.
- The strongest positive-looking confirmed-H shadow scenario remains weak: frozen primary net PnL +$0.15 over 65 signals; all 18 latency/offset scenario confidence intervals span zero. A post-hoc 2¢ scenario was +$6.07 but turns negative at 2-second latency; inferred public-book fills are the key execution weakness.
- The January 2027 FedWatch residual remains a data-access gate: no free historical workbook cadence/terms were verified, and the paid API was not purchased. No Polymarket books were opened.

Reproducible local TSA catalog screen: `research_platform/cycles/20261208_tsa_checkpoint_volume_metadata_gate/current_catalog_scan.py`. It was rerun successfully on Dec. 8; output records 27 matches and zero currently accepting matches. No prices, outcomes, accounts, or orders were accessed.


## CME source gate and research-integrity note — 2026-12-08

- Rechecked the official CME FedWatch user guide in the rendered browser. Section 2 confirms one year of historical probability data and per-meeting Excel downloads containing raw historical probabilities. It does not specify the workbook sampling cadence, timestamp semantics, or workbook reuse terms.
- The embedded QuikStrike FedWatch tool returned a visible content-load error when opened directly. No January 2027 workbook link or workbook was observed. The residual candidate remains parked; there is still no historical test and no Polymarket quote/book inspection.
- During workspace discovery, a path inventory listed filenames, then a command printed the complete strategy registry and the first 180 lines of the holdout scope note; output was truncated. That output is quarantined from candidate selection, novelty, tuning, scoring, validation, and holdout claims. No raw capture/quote/outcome/V8/account/order/holdout payload was intentionally read or changed. Detailed local record: `research_platform/HOLDOUT_SCOPE_NOTE_20261118.md`.


## Additional candidate screens — 2026-12-08

- **NegRisk complete-set buying:** A precommitted one-YES-share-per-outcome screen found a $5 minimum order on all 72 legs across the first 10 eligible events, so that fixed-size strategy is not executable. The subsequent book/fee snapshot spanned 114.989 seconds versus the 60-second protocol. All its quotes, fees, and derived edges are quarantined and cannot support an edge or PnL claim. No account or order endpoint was used; no orders were placed. Local report and preserved data: `research_platform/cycles/20261208_neg_risk_complete_set_arb/REPORT.md`.
- **NBA external odds:** The public ParlayAPI preview returned the precommitted Celtics–Hawks matchup without a key, but a focused Gamma search returned no exact game-winner market, so the screen stopped before CLOB depth/fee comparison. The preview response included an aggregate Polymarket odds row; the whole response is quarantined and was not used to calculate consensus or edge. Local precommit/result: `research_platform/cycles/20261208_external_odds_celtics_hawks/`.
- **Current discovery status:** These are bounded no-go results, not evidence that all variants are unprofitable. No candidate has yet shown repeatable, executable net profit. The $3 loss halt remains in force and live orders remain off.


## NYC weather bracket screen — 2026-12-08

- Frozen candidate: NYC daily high at KLGA, using routine METAR and an archived pre-cutoff 06Z NBM forecast. The 29-day empirical residual calibration is exploratory and small; it is not robust OOS evidence.
- Public Gamma metadata showed the 11 matching brackets are V2, with YES/NO position IDs, $5 minimum order notional, and enabled taker fees (rate 0.01, exponent 1, taker-only). The existing live engine is V1-only, so this market family is unsupported by that engine until a separately audited V2 migration. No order/account endpoint was accessed.
- The precommitted 22-book batch returned all expected asset IDs, but its book timestamps spanned 39.369 seconds against the 10-second synchronization limit. The raw batch is preserved at `research_platform/cycles/20261208_weather_nyc_high/CALIBRATION/WEATHER_BOOKS_BATCH_RAW.json` (SHA-256 `c4a85694377a73943fe42cf18ff2e31a974ff810c0fafce64a01a9611f2fdba9`). The snapshot was quarantined before quote scoring; no prices, fees, or derived edges were used. Integrity note: `research_platform/HOLDOUT_SCOPE_NOTE_20261118.md`.
- Clarification: $5 minimum order notional is not a $5 maximum loss or stake cap. It does not override the prior $3 pilot loss halt. This screen authorizes no order.
- **Result:** candidate remains research-only and unpromoted. Next useful step would require a fresh, precommitted synchronized quote capture plus a stronger weather calibration and V2-compatible execution review; do not reuse the quarantined batch.

## Operational context

Official Discord/API notices are platform-change evidence, not strategy edge. Protocol V2 needs version-aware IDs and ExchangeV3/approval/balance handling; see the official [V2 overview](https://docs.polymarket.com/migrate/polymarket-v2/overview) and [API integration guide](https://docs.polymarket.com/migrate/polymarket-v2/api-integrations). The [market clarification API](https://docs.polymarket.com/changelog/predictions) is useful for rules and operational gating. Current discovery has not established an executable profitable strategy. Live orders stay off under the existing loss halt.


## Live-engine offline recheck — 2026-12-08

- In the intended local Python 3.11 test venv, `test_safety_controls.py` passed **52/52**, `verify_safety_profile.py` passed **337/337**, `preflight_order.py` passed **9/9**, and `py_compile` passed for the engine, monitor, and safety tooling.
- The preflight reported **NO ORDER POSTED** and made no network or authenticated CLOB call. This verifies local mocked safety behavior only.
- Known blockers remain: V1-only order support (V2 markets stay fail-closed), account-wide inventory coverage is not proven, prior $3 loss halt remains in force, and remote source/config/account parity was not inspected. Live orders remain off; no restart or halt reset is justified.


## Engine startup inventory gate — 2026-12-08

- Local monitored startup now fails closed unless account-wide inventory scope has been verified; the engine defaults this flag to false, and no production code currently sets it true. This closes the path where an empty local portfolio could be mistaken for proof of an empty wallet. The flag is a blocker, not an inventory proof or authorization.
- Local Python 3.11 safety unit suite passes **53/53**, including the new regression. The $3 loss halt remains unchanged; no account, VPS, service, or authenticated endpoint was checked, and no orders were placed.
- Remaining work: implement and independently review a complete wallet/token enumerator (including inactive and resolved/unredeemed positions), plus dual V1/V2 order/balance/fill/fee/settlement support. Live starts remain blocked.


## CPI bracket forecast candidate — 2026-12-08

- An independent scout precommitted a Cleveland Fed headline CPI month-over-month nowcast distribution for BLS first-release 0.1-point brackets. Its public Gamma metadata screen reported 10 accepting V1 NegRisk markets, $5 minimum notional and taker-fee metadata; no CLOB books/prices, accounts, or orders were queried.
- The historical screen did not complete. Its unfiltered Cleveland Fed chart download contained 162 chart entries, and the parser walked every row before stopping on a coverage mismatch. Quarantine the full response and parsed rows; October 2026 CPI belongs to the protected Nov. 13–20 window. The precommit is amended to exclude that period, but the current source cannot provide an evidenced date-constrained immutable vintage. The local screen now fails closed and was verified to stop before another request.
- **Status: parked.** No calibration, quote edge, or profitability result exists. Do not reuse the quarantined source or target-release nowcast. The official source documents daily nowcasts and historical sequences, but does not promise immutable as-issued vintages: [Cleveland Fed nowcasting page](https://www.clevelandfed.org/indicators-and-data/inflation-nowcasting).
- The live engine's account-wide inventory gate is locally fail-closed by default; no production path establishes verification. The $3 loss halt stays unchanged, live orders stay off, and nothing was deployed.


## BTC funding-drift candidate — 2026-12-08

- A new contrarian BTCUSDT funding-extreme hypothesis was precommitted for exact Polymarket hourly Up/Down intervals. Gamma metadata-only discovery found a one-hour contract family with Chainlink 60-second TWAP settlement; no books, prices, accounts, or orders were accessed.
- Independent adversarial review found the original timing rule could leak same-settlement values and hardcoded funding schedules are unsafe. The amendment requires a strictly earlier row received before market open and observed, not assumed, funding times.
- A public Binance availability collector compiles, but direct API probing returned HTTP 451 from this environment. No funding values were fetched and no capture file was created. The candidate is paused; do not run a backtest using same-time final settlement rows or substitute another source without a new precommit.
- Discord review used the user's already-signed-in Chrome session. Current checked API-announcement view showed the Nov. 24 clarification endpoint notice; status-alert view showed completed Nov. 24/27 maintenance. The ideas channel included bot-rendered live market price tables; the whole rendered view is quarantined from candidate selection, tuning, scoring, and validation. No messages were sent.
- No candidate has credible executable net-profit evidence. Live orders remain off under the prior $3 loss halt.


## Follow-up: source restriction and operational announcement — 2026-12-08

- The BTC funding candidate's public Binance endpoint returned HTTP 451 from the shell. Opening the same public URL in signed-in Chrome produced Binance's restricted-location message. No values were fetched; the collector created no capture. Park this source path and do not route around the restriction or substitute another exchange under this precommit.
- The official Polymarket Discord `#announcements` channel had a Dec. 4 notice offering review requests for losses caused by incorrect WebSocket updates on Dec. 2. No pilot account history was checked, so applicability is unknown; no form was opened or submitted.
- The already recorded `#polymarket-ideas` view displayed bot price tables; those values remain quarantined. No Discord content was posted or any trading action taken.


## NBA Dec. 10 minutes candidate — scope deviation and park

- A player-prop minutes-residual hypothesis was precommitted against a fixed Dec. 10 NBA slate. The documented exact-date Gamma query returned HTTP 406.
- The scout then traversed 155 rows from the broader active NBA tag feed despite the precommit requiring only fixed-slate mapped markets. The scout reports raw responses were not printed/saved and only a sanitized zero-match artifact was persisted, with price/outcome fields discarded. The query exceeded the frozen scope; quarantine all broad-feed responses and derived metadata. The sanitized zero-match artifact does not show that eligible Dec. 10 contracts are absent.
- The candidate is parked. No books, prices, outcomes, accounts, or orders were queried; no profitability claim is supported. Any future attempt requires a new precommit.


## Additional candidate/source gates — 2026-12-08

- **Cleveland Fed November 2026 headline CPI-MoM brackets:** the frozen candidate's exact event exists: 10 active, accepting V1 NegRisk brackets, $5 minimum notional. A bounded metadata-only search was sanitized to research_platform/cycles/20261208_cleveland_fed_cpi_mom/GAMMA_METADATA_SANITIZED.json (SHA-256 6333f2928b9261baa42f6c70434c637932c7953ff9be1085261015bb285da87b). The official Cleveland Fed page says daily nowcasts update on business days and describes historical chart sequences, but also says a long real-time history of this series is not available. That fails the frozen requirement for timestamped, as-issued historical vintages. Park before quotes; no calibration/backtest, CLOB data, account call, or order. Local disposition: research_platform/cycles/20261208_cleveland_fed_cpi_mom/FEASIBILITY.md.
- **FDA advisory vote to approval by explicit date:** precommit was created before market metadata. Bounded price-blind Gamma search found no future exact named-drug/by-date contract; the historical timestamped cohort is also unverified. No-go now; no prices/books/outcomes/accounts/orders. Local artifacts: research_platform/cycles/20261208_fda_advisory_votes/PRECOMMIT.md and FEASIBILITY.md.
- **Combo/RFQ logical-equivalence screen:** frozen first page of 100 eligible markets had no obvious same-event sports pair; conclusion applies only to that page. Quote prices/volume were discarded. Public RFQ last-look flow is authenticated and no public historical fill evidence was established. Bounded no-go. Local report: research_platform/cycles/20261208_combo_rfqs_logical_equivalence/REPORT.md.
- **SCOTUS opinion-timing screen:** its broad search exceeded the frozen exact-match scope and its renderer printed beyond its cap. The full response and derived identities are quarantined; eligible-contract count is unknown. No-go as unscorable, with no prices/books/outcomes/accounts/orders. Local report: research_platform/cycles/20261208_scotus_opinion_deadline/REPORT.md.
- **Discord source refresh:** the signed-in official #announcements view showed the Dec. 3 LFMP notice for certain newly created V2 sports markets from Dec. 14, with exact cut-over details still forthcoming in that post. The visible #developers latency discussion was anecdotal and contradictory, not a strategy signal. The API channel still showed the Nov. 24 clarification-endpoint release as its latest visible API announcement.
- **Research-integrity note:** an overly broad recursive text search crossed into work and emitted protected-period paths/text in truncated output. The output is quarantined and is not used in candidate selection or scoring; detailed note appended to research_platform/HOLDOUT_SCOPE_NOTE_20261118.md. No protected data was intentionally changed.
- No strategy has repeatable executable net-profit evidence. Preserve V8, captures, and holdouts. The $3 pilot loss halt remains unchanged, live orders remain off, and no live order was authorized.



## Bounded macro scouts and stale engine audit — 2026-12-08

- **DOL claims → BLS unemployment-rate direction:** the candidate was precommitted before market inspection. The planned 24-month as-issued sample could not be extracted/reconciled: bulk requests to official DOL/BLS sources returned HTTP 403, and no verified machine-readable DOL vintage export was found. Individual dated PDFs did not establish a complete denominator. No Brier/log score and no Gamma market query; stop at the source gate. Local artifacts: `research_platform/analysis/dol_claims_unemployment_rate_lead_scout_20261208/PRECOMMIT.md`, `FEASIBILITY.md`.
- **USDA crop-condition → yield revision:** the frozen idea had no exact active/accepting 2027 U.S. corn yield/production contract in the bounded official Gamma metadata query. No historical score or prices; bounded no-go only. Local artifacts: `research_platform/cycles/20261208_usda_crop_condition_yield_signal/PRECOMMIT.md`, `GATE_RESULT.md`.
- **SPX close-resolution lag:** the frozen date-specific idea found no exact-date SPX/S&P 500 contract in the bounded official Gamma search. No quotes, books, or account/order calls. Bounded no-go only. Local report: `research_platform/cycles/20261208_spx_close_resolution_lag/REPORT.md`.
- **Saved live-engine snapshot check:** the offline Python 3.11 verifier for the local Nov. 13 snapshot passed **334/334** simulated checks. It uses a fake CLOB and does not establish production/VPS state or profitability.
- The adversarial review found that this dated snapshot's config permits **$25** maximum exposure, 6-share orders, and a 50-share per-token inventory cap; the inspected engine/config/verifier contain no $3 pilot loss-halt enforcement. The code also allows sub-minimum dust inventory to ride to resolution, and startup continues if open-order discovery fails; account-wide unresolved inventory is not proven, and V2-named SDK types alone do not show market-version routing. Do not treat this snapshot as restart-ready or as the newer local safety-gated engine.
- The signed-in Discord session is visible as `dogemama` in Polymarket Developers; no further authentication is needed. No messages were sent.
- No live service/account state was checked or changed, no orders were placed, and no raw capture or holdout data was changed. These are bounded discovery results and a stale-snapshot audit, not evidence that an edge has or has not been validated.




## NFL playoff Elo feasibility — 2026-12-08

- A precommitted point-differential/Elo model targeted team-to-make-playoffs contracts for the 2026 NFL regular season. Bounded price-blind official Gamma search found 32 exact-team 2027 playoff contracts, 28 active/open/accepting. Exact Atlanta metadata showed 5-share minimum and fees enabled; no fee rate, prices, or books were queried.
- The frozen 2018–2024 weekly backtest did not run: the dated game panel was not reconciled and no official-tiebreaker simulator was verified. A wins-only substitute would break the precommit. Therefore there is no denominator, Brier score, skill result, or executable edge claim. **Do not advance yet.**
- This model is distinct from the earlier NFL playoff logical-pair work, but it is not a new market family. Local artifacts: `research_platform/cycles/20261208_nfl_playoff_futures_pointdiff/PRECOMMIT.md` and `REPORT.md` (SHA-256 `15592f5503d45ac47b4c32221cf4e590cc55c3f5a81da50565228cf95d16c140`).
- No price/book/outcome/account/order calls beyond the bounded metadata gate; no live action or holdout changes.




## Correction: NFL public data download scope — 2026-12-08

The NFL Elo feasibility section's “no ... outcome” wording means no Polymarket settlement outcomes were queried. For the proposed historical forecast test, the full public nflverse `games.csv` was downloaded and a 2018–2024 regular-season subset was retained for row counts. The full file also contains 2026 rows and sportsbook-odds fields; it is quarantined at `/tmp/nflverse_games.csv` (SHA-256 `ec9f6cc92af02fd14e8e85440a15c1e0239b14025c4dcba9fe1c85d82f57e1c0`) and must not be reused for scoring or untouched-holdout claims. No 2026 outcomes or odds were intentionally analyzed; no Brier forecast was run. The download did not modify any existing holdout or capture file. Local integrity note: `research_platform/HOLDOUT_SCOPE_NOTE_20261118.md`.




## NFL Elo implementation follow-up — 2026-12-08

The 2018–2024 nflverse schedule/results archive is now available as a filtered local subset (1,855 regular-season rows; seasonal counts 256, 256, 256, 272, 271, 272, 272; the 2022 count reflects the canceled Bills–Bengals game). It has not been reconciled team-by-team to official standings. The frozen Elo specification simulates future win/loss outcomes only, but faithful NFL playoff qualification can depend on future score/touchdown tiebreakers. It specifies no scoreline generation law, so no faithful qualification probabilities or Brier score can be produced without changing the model. No alternative model was tested. See local `research_platform/cycles/20261208_nfl_playoff_futures_pointdiff/FOLLOWUP_IMPLEMENTATION_GATE.md`. The raw full-history source remains quarantined; do not use any 2026 rows or odds fields for validation.




## Cross-venue and FEC candidate gates — 2026-12-08

- **NFL cross-venue arb (Vikings–Patriots, Dec. 10):** one bounded price-blind Polymarket Gamma search did not surface the exact matchup. Kalshi metadata did surface its event. Without a Polymarket counterpart, no settlement match or price comparison was possible. No orderbooks/prices/fees/accounts/orders were queried. Bounded no-go only. Local artifacts: `research_platform/cycles/20261208_crossvenue_nfl_vikings_patriots/PRECOMMIT.md`, `GATE_RESULT.md`.
- **FEC fundraising → 2028 nominee:** the scout queried Gamma before running its precommitted historical FEC test, reversing the required sequence. Quarantine the complete query output and derived event metadata; do not reuse it. No FEC data or model score was produced, so there is no candidate result. Local artifacts: `research_platform/analysis/20261208_fec_fundraising_nomination/PRECOMMIT.md`, `REPORT.md`.
- Neither screen shows an edge or justifies live testing. No orders were placed; live trading remains off.




## External paper lead: negative-risk sell baskets — 2026-12-08

A recent preprint, [Combinatorial Arbitrage in Prediction Markets](https://arxiv.org/abs/2610.23517), reports 125,095 executable windows in a June 23–August 3, 2026 full-depth capture; among fully settled portfolios it estimates 2.2% guaranteed profit on $113.7M of committed capital after fees. This is an external paper result, not evidence for our engine or a reproducible current edge. Its own one-second-delay sensitivity reports 54% full fills and 22% of delayed orders losing at resolution because multi-leg execution can become unbalanced. A prior local 1-share buy-complete-set screen failed its venue minimum; a separately precommitted sell-basket variant is now being tested with minimum-size, synchronized depth, fee, delay, and partial-fill constraints. It will not reuse the quarantined prior book snapshot, access accounts, or place orders. The existing $3 halt and live-off state are unchanged.




## Clean FEC source-feasibility reattempt — 2026-12-08

A new precommit was frozen before FEC data access. The official presidential-reports page loads rows from OpenFEC, but the bounded report endpoint returned 403 with the public key embedded in that page; earlier DEMO_KEY probes later returned 429. Current candidate/committee metadata cannot reconstruct each cutoff's active denominator. Zero of ten party-cycle observations met the precommitted as-of filing/committee requirements, so no historical score and no Gamma query were run. This is an access/denominator no-go, not evidence for or against the signal. Local result: `research_platform/analysis/20261208_fec_fundraising_nomination_clean/FEASIBILITY_REPORT.md` (SHA-256 `8b1a9dfced2727571a666e32e1842b739ec454bd205c8c22b7df09eab676ddfc`).



## Executable alpha follow-up — 2026-12-08

- **NegRisk sell-basket REST screen:** two rules-qualified CPI events were captured for 15 minutes: 450/450 batches returned all 36 books, but 0/450 met the frozen ≤1-second timestamp-spread rule (minimum spread 10.120 seconds). This is a timestamp-data no-go, not evidence that basket arbitrage is unprofitable. Full result: `research_platform/cycles/20261208_neg_risk_sell_basket_arb/FINAL_REPORT.md`; raw capture SHA-256 `d323c946a3fd2337b10b27f938fe1dd6faf2abb138e818140080246e05004c19`.
- **Separate NegRisk sell-basket WebSocket screen:** public read-only market-channel capture completed with 36 initial books and 301 two-second samples over ten minutes. Hash/count audit passed; 59/59 text PINGs had PONGs, and sample intervals were 1.9924–2.0077 seconds. Across 600 delay-eligible sample/event states, 0 passed the fee/depth/net trigger; there were no delayed pairs or PnL claims. This is a bounded no-signal result for these two CPI events and this window, not proof of no edge. Result: `research_platform/cycles/20261208_neg_risk_sell_basket_ws/RESULT.md`; local integrity note: `PROCESS_AUDIT.md`.
- Adversarial review found capture/scorer risks and confirmed they do not overturn this bounded no-signal result after audit. The source now refuses overwrites, normalizes price keys, tracks PONG deadlines, and checks file hashes before scoring. The historical run manifest did not embed its capture-script hash; the known launch hash and this limitation are recorded in the process audit.
- **Cross-venue parity:** a bounded scan matched 20 Polymarket binary candidates against 36,249 active Kalshi markets closing within seven days; exact settlement-family matches were 0. No books or fees were inspected. Local report: `research_platform/cycles/20261208_crossvenue_7day_parity/REPORT.md` (SHA-256 `388c8a275910ef0569da1d190cad9f446204bb204119381995814cd1c2f914fa`).
- Next candidate is a fresh metadata-gated test of the rules-qualified Perplexity IPO market, under a separate precommit and public WebSocket capture. Earlier CPI/REST protocol gates and results remain unchanged.
- No strategy currently has credible executable net-profit evidence. No accounts/orders were accessed and no orders were placed. The existing $3 live-loss halt remains in force; live orders stay off.


## Follow-up event family and market-value scans — 2026-12-09

- **Perplexity IPO market-cap NegRisk basket:** exact event 145689 remained active with eight exhaustive outcomes, 5-share minimums, and 5% taker fees. A corrected, single-connection public WebSocket screen captured 300 maintained states and 299 two-second delayed pairs; all had full 50%-haircut basket depth, but zero passed the fee/reserve/extra-tick net-profit gate. This is a bounded shadow no-go for one event/window, not proof the method never works. Full report: `research_platform/cycles/20261208_neg_risk_perplexity_sell_basket/FINAL_REPORT.md` (SHA-256 `e49d4741909aae8cd829d5a8931b623c9f9c7e3d0aa6f2aad79289707c324857`). Raw WebSocket capture SHA-256 `a9e4f77d6d866f22f9ce6d8a308bd1059c3232cf5ba5a7c67261431111a71639`.
- **UFC bookmaker value:** 13 Polymarket UFC 335 moneyline matchups matched the official card. Oddschecker did not expose named bookmaker rows with quote timestamps, so no independent odds qualified under the frozen source gate; no CLOB books or edge calculations. Bounded source-quality no-go. Report: `research_platform/cycles/20261208_ufc_bookmaker_value/REPORT.md` (SHA-256 `f8f5a574bfc0a5abab7b5c63a579ef8b2c39acb5cc3db014044b1241bb8d89e3`).
- **New candidate underway:** public Chainlink reference price versus short-horizon Polymarket BTC Up/Down near-expiry pricing; metadata/source gate and precommit precede any price capture. This is distinct from the parked exchange-funding hypothesis.
- No edge has met repeatable executable net-profit criteria. All experiments remain public-data/no-order research; live orders remain off under the existing $3 loss halt.


### Perplexity capture audit clarification

Post-run review found no tick_size_change frames and no parser errors; the fee/depth scorer had 299 delayed states, zero depth rejects, and no qualifying delayed state. The report supports a bounded delayed-state no-signal result, not a full source-trigger-to-fill backtest. The final report stores hashes for raw, normalized, sampled, and status files; the local audit note is `research_platform/cycles/20261208_neg_risk_perplexity_sell_basket/INTEGRITY_AUDIT.md` (SHA-256 `9914906fa78f09bffd24750c1111c0b58f1905e6d57d3f6f9f2e51bddb13ffd3`).


## Official Discord refresh — 2026-12-08

- The signed-in official #clarifications feed posted eight GPT release-market rule updates today removing the phrase “or an Astra-branded release meeting these criteria.” These are outcome-scope changes; do not model those markets using the prior language.
- The same feed posted a US–Iran ceasefire-market dispute notice: a team clarification, if any, was scheduled for 5:00 PM ET on Dec. 8, with the book to be cleared then regardless. At 2:00 PM ET the official follow-up said the review-window sources did not establish a qualifying military action by the market deadline. This is a market-specific rules/resolution update, not a reusable signal.
- #announcements: Holding Rewards rise from 3.25% to 5% annualized on eligible markets from Dec. 9 at 00:00 UTC; rate can change. The Dec. 3 notice still says LFMP begins Dec. 14 for newly created V2 soccer, tennis, and esports markets; exact cutover details were not in that visible post.
- #announcements also reiterates Protocol V2 routing: newly created crypto/finance/commodities/weather markets from Dec. 1, and major sports future-game markets from Dec. 2, are V2; existing V1 markets stay V1.
- #api-announcements latest visible API change remains the Nov. 24 public Gamma `GET /market-clarifications` endpoint; fields include `clearBook`, transaction timestamp/hash, and state. The Oct. 28 experimental WebSocket rewrite remains explicitly beta/limited-scale (10 connections per channel per IP in that notice), not a production guarantee.
- #market-updates most recent visible items through Dec. 2 are refund notices for affected markets. #status-alerts history visible here ended with completed Nov. 27 CLOB/WebSocket maintenance; this is not a live status check.
- BTC near-expiry scout follow-up: candidate duplicated the previously rejected TWAP terminal-probability study and was retired before price/book access; no new capture. This supersedes the earlier “underway” note above.

No Discord messages were sent. No account/order data or prices were accessed. These notices identify integration and resolution risks; they do not establish an alpha edge. Preserve the V1/V2 fail-closed engine behavior and keep live orders off.

## Dec. 9 UTC continuation — BOC and holding-reward screens

- **Bank of Canada Dec. 9 decision:** exact metadata mapped the official 2.50% target and Q3 MPS median forecast to the no-change bracket. The survey does not provide a calibrated probability distribution for this meeting; its year-end deviation probabilities are relative to each respondent's own forecast. The precommitted source gate therefore stopped before quote/book inspection. No performance or profitability evidence. Local artifacts: `research_platform/cycles/20261208_boc_decision_mps_source_gate/PRECOMMIT.md`, `GATE.json`.
- **Holding-reward matched YES/NO carry:** the 2028 Democratic nominee event has 128 component markets; a fresh allowlisted metadata projection records 60 active/open/accepting, all V1/NegRisk, 5-share minimum, with market fee metadata. Projection SHA-256: `b156e1cab03d4214ad7fbc14578d20ac84c7cd7419d3858cdac3e32eb47af415`. The earlier cohort remains quarantined because one metadata response exposed a quote; no prices were scored, and no clean independent event was substituted. No positive executable net result is established. Local result: `research_platform/cycles/20261208_holding_reward_complete_set_carry/RESULT.md`.
- The Discord session is authenticated as `dogemama`; no sign-in or exporter token is needed. No messages were sent. No account/order endpoints or orders were used. Live orders remain off under the prior $3 halt; V8, captures and holdouts remain unchanged.

## BBL live-model candidate audit — 2026-12-09 UTC

- The price-blind BBL chase model ran on the frozen splits. Its calibrated Brier gains over the training-rate constant were small and both match-clustered intervals included zero; the calibration slope was -0.0447. This is not evidence of an edge over executable Polymarket prices.
- Adversarial code review found that successful terminal chase states are omitted asymmetrically, a revised-target case entered the calibration sample, and the precommit-required over-decile diagnostics / consistent scoring-weight uncertainty are absent. Treat the existing historical result as **invalid for promotion or price comparison** pending a new frozen implementation. The 2024/25 and 2025/26 evaluation seasons have already been consumed for this candidate; do not describe them as untouched in future work.
- Prospective screen stopped before quotes: Cricket Australia live scoreboard endpoint/schema, cadence, receipt-time capture, and market protocol version remain unverified. No book/price/account/order access or order placement occurred. Local report and audit: `research_platform/cycles/20261208_bbl_chase_win_probability/REPORT.md`, `ADVERSARIAL_REVIEW.md` (SHA-256 `54f01912db321b0f51fda800622252c465eacec24e9de0da959a27acd78bea01`).
- The $3 live-loss halt remains in force; live orders stay off. Continue scouting for a distinct source-qualified, executable edge; do not reuse the consumed BBL evaluation seasons to validate a retuned model.

## Additional independent scouts — 2026-12-09 UTC

- **Nasdaq closing-auction imbalance → SPX threshold:** no-go at source/novelty gate. Official NOII access is subscription-only; the nearest Polymarket target overlaps the already-screened SPX close-resolution lane. No prices/books inspected. Do not re-run as a “new” candidate without a distinct target or an authorized public data source.
- **Starship Flight Test 16 launch deadline:** exact V1 market and Dec. 15 deadline mapped price-blind, but official SpaceX pages had no dated Flight 16 schedule and nearby USCG restriction notices did not uniquely identify Flight Test 16. No flight-specific, recoverably timestamped source passed the frozen gate, so no quotes/books were inspected. No alternative flight market substituted. Full local result: `research_platform/cycles/20261209_spaceflight_launch_window/RESULT.md` (SHA-256 `3ae69339dfb8e8de6ecae095f4e999e777c8a2af3d3b54102ed679b043daf3d7`).
- Neither screen produces an edge. Continue with a genuinely distinct public source/market pair; maintain the $3 loss halt, live-off state, and holdout/capture preservation.

## External quant-paper audit — 2026-12-09 UTC

- Reviewed the SSRN preprint “From Forecasting Tool to Financial Asset: Evidence of Persistent Arbitrage in Prediction Markets” (June 2026). Its reported Clarity Act spread is based on a single event and daily last-trade/closing-price observations, not synchronized executable books/depth. Its Polymarket contract is specific to the named Clarity Act while the paired Kalshi contract covers any qualifying crypto-structure bill; settlement equivalence is not guaranteed. Repeated daily observations are not independent event opportunities, and current fees are market-specific. Do not treat its average spread or t-test as executable arb evidence.
- A broad web-search response used to locate the paper exposed live Kalshi market snippets. The complete response is quarantined from candidate selection/scoring; no displayed prices were used or saved, and no subsequent market quotes/books were queried. Local audit: `research_platform/cycles/20261209_ssrn_crossvenue_arb_paper_review/REPORT.md` (SHA-256 `4f5282b9e5b817bdc62d228687679004e92ffea7146d78a7f35ce7f981f5ac57`).
- This is a paper-method no-go, not a new strategy result. No account/order calls or orders; live orders remain off under the $3 halt.

## PGA-to-Best-Picture source gate — 2026-12-09 UTC

- A frozen PGA Darryl F. Zanuck winner → 2027 Academy Best Picture signal found an active price-blind Oscars 2027 event, but the PGA's official year-level archive currently exposes only 2021–2026 results; the precommitted 2000–2025 historical test cannot be completed from primary sources. The Academy nominee database is complete through the 2025 ceremony. Stopped before exact market rules or prices/books; do not substitute secondary winner lists or change the split. Result: untested/source-gate no-go, not evidence for or against predictive ability. Local artifacts: `research_platform/cycles/20261209_pga_best_picture_signal/PRECOMMIT.md`, `RESULT.md` (SHA-256 `9502a0e3c1ac7ddd4f637006aab9802f1352fa0c11d24ddc7c31091c9607a201`). No account/order calls or orders.


## Holding-reward Republican nominee carry — 2026-12-09 UTC

- The exact official Republican Presidential Nominee 2028 event appears on Polymarket’s [eligible Holding Rewards event list](https://help.polymarket.com/en/articles/13364459-holding-rewards). Price-blind Gamma metadata contained 128 markets, 44 active/open/accepting; those 44 show binary Yes/No rules, V1/NegRisk metadata, 5-share minimums, and a 5% taker fee schedule.
- The official [market-clarifications endpoint](https://docs.polymarket.com/api-reference/markets/list-market-clarifications) returned four records for the event, all `success` with `clearBook=true`. The frozen precommit treats any clarification/clear-book record as a stop pending a new precommit. **No-go before books or prices**; no carry return or profitability claim.
- The official [Dec. 9 changelog](https://docs.polymarket.com/changelog/predictions) says Holding Rewards rose from 3.25% to 5% annualized at 00:00 UTC on Dec. 9 and remains variable. This program rate does not change the clarification gate or establish guaranteed profit.
- Local evidence: `research_platform/cycles/20261209_holding_reward_rep_nominee_carry/RESULT.md`, `PRECOMMIT.md`, and allowlisted metadata/clarification projections. No account/order calls or orders. The $3 live-loss halt remains in force; live orders remain off; V8, captures, and holdouts are untouched.
