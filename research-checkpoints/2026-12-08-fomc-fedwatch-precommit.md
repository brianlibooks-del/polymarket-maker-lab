# FOMC FedWatch residual candidate — 2026-12-08

Local full precommit: `research_platform/cycles/20261208_fomc_fedwatch_residual/PRECOMMIT.md`
Local SHA-256: `635e0f7321500093d4aa6bc569ffbee20604d2beea38ac5db190514a9abbd2e4`

Hypothesis: compare CME FedWatch's timestamped target-rate outcome distribution with the executable prices of exactly matched Polymarket FOMC contracts. Trade in paper only when forecast probability clears fees, latency, and slippage. Novelty and profitability are unproven; no Polymarket markets, prices, books, outcomes, or account data were examined.

Integrity: a scout's search output contained current-news snippets about the December 2026 FOMC decision. Exclude that meeting and derivatives; the local precommit begins with a later meeting. The exposure is recorded in `research_platform/HOLDOUT_SCOPE_NOTE_20261118.md`.

Feasibility from primary sources: CME says FedWatch uses 30-Day Fed Funds futures and provides historical target-rate probabilities, including downloadable raw history per meeting; its probabilities rely on assumptions including 25bp move increments and proportional EFFR response. The Fed publishes meeting calendars and statements. Links: [CME FedWatch guide](https://www.cmegroup.com/tools-information/quikstrike/cme-fedwatch-tool-user-guide.html), [CME methodology](https://www.cmegroup.com/articles/2023/understanding-the-cme-group-fedwatch-tool-methodology.html), [Federal Reserve calendar](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm).

No profitability test has run. Next step is exact rule mapping for a future meeting and confirmation that timestamped CME vintages can be joined to archived Polymarket full-depth books. Live orders remain off.