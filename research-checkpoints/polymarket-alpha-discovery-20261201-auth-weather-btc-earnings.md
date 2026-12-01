# Polymarket research checkpoint — 2026-12-01

No profitable, executable strategy is established. Live orders remain off; this checkpoint contains no secrets, raw books, live quotes, account data, or holdout payloads.

## Research progress

- PMData credential path is verified without exposing the key: a deliberately nonexistent archive request returned 404 with the local key and 401 without it. No archive was downloaded by this auth check.
- Daily-rain NWS CLI screen is frozen at `research_platform/analysis/daily_rain_cli_release_value_20261201/PRECOMMIT.md` (SHA-256 `80b7290db6ce05be7ca27554b1ec44c23b5b6e32c9d88528b78b2cba1a573fca`). The metadata-only Nov. 8 cohort has 10 city markets. Exact rules could not be retrieved from the official page/API, so no L2 files or date-specific NWS reports were downloaded. Rule gate remains open. Search-rendered weather prices/volume/context are quarantined and excluded from selection/scoring.
- BTC 15-minute on-chain taker-flow markout screen is frozen for 2026-11-09. One PMData 15-minute on-chain bundle was downloaded under the precommit (24 quota units); the archive hash matches its manifest. Five original tests passed. Adversarial review found that the replay stopped at the first post-cutoff row and could miss a later receive-time regression. The code now scans the full market file for regressions and includes a synthetic terminal-cutoff regression test; six tests pass. A full corrected replay is currently running. The earlier aggregate output is provisional and must not be cited as the final no-go until that replay completes.
- A metadata-first prospective Salesforce EPS release-timing lead exists for Dec. 2. Salesforce IR scheduled its Q3 FY2027 results after market close, with a 5 p.m. ET webcast. Exact Polymarket rule text and public book access are not verified. Market-page odds/volume/context rendered incidentally are quarantined; no book capture or order was made.
- A delegated CPI scout loaded protected-window metadata before filtering; all CPI catalog-derived results from that pass are quarantined. The scope note records this and the weather/Salesforce page exposures.

## Next actions

1. Finish the corrected BTC replay; independently verify denominators and summary hashes. Even a positive event-time midpoint markout would be a lead only, not an execution/P&L result.
2. Keep the Nov. 8 weather screen unscored until exact contract rules and historical fee/tick/minimum-size parameters are obtained.
3. For Salesforce, proceed only with a separately frozen no-order protocol if exact rules, public data access, and accepting-orders status can be verified before the release; otherwise mark the event missed.
4. Continue generating distinct candidates outside protected inputs. Do not place live orders or alter the $3 loss halt.
