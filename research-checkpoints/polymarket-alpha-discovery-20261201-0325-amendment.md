# Alpha discovery correction — 2026-12-01 03:25 UTC

## Quote-page quarantine

An independent feasibility reviewer opened Polymarket's public `/all/box-office` page. Current odds appeared in that agent's tool response; the agent reports none were used or retained. Treat all markets visible in that response as contaminated. Exact condition IDs were not exposed in the response, so the box-office forward cohort is restricted to exact markets created after 2026-12-01 03:30 UTC. No displayed prices or volumes are being used.

Separately, an agent opened the current Dota 2 November-versus-October SteamCharts comparison market. Exclude that exact condition/tokens and Dota 2 app ID 570 from any SteamCharts candidate. No odds were used in the Steam source audit.

## New non-microstructure candidate

A future SteamCharts monthly-average comparison now has a local precommit: exact-rule contracts only, same-game hourly count histories, a frozen trailing-seven-day nowcast and empirical residual model, first scheduled positive-EV marketable observation, five-share full-depth/fee/tick stress, no orders. First gate is whether SteamCharts exposes sufficient within-month hourly history and whether it reconciles with the exact market resolution rule.

## Current integrity status

- Deep-book withdrawal capture remains read-only and live. It had a large historical receive-data gap and is not eligible for a full-window score under its frozen completeness decision. Preserve the remaining capture and do not report a strategy P&L.
- Weather fixed-time capture is preserved as a protocol deviation; no scoring.
- No account endpoints, live orders, or protected holdouts were used.

Local artifacts:
- `research_platform/analysis/steamcharts_monthly_comparison_nowcast_20261201/EXPERIMENT_CARD.md`
- `research_platform/analysis/steamcharts_monthly_comparison_nowcast_20261201/AMENDMENT_20261201T0325Z.md`
- `research_platform/analysis/box_office_opening_weekend_nowcast_scout_20261130/FORECAST_BRACKET_VALUE_AMENDMENT_20261201T0315Z.md`
