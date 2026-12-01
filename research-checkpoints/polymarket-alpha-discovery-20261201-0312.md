# Polymarket alpha-discovery checkpoint — 2026-12-01 03:12 UTC

## Current decisions

- NFL five-share YES-book imbalance exact rule: reject for its frozen cohort; see the prior checkpoint for the measured negative replay. This does not reject every imbalance family.
- Deep-book quote-withdrawal screen: no strategy P&L or quote values inspected. Metadata-only coverage review found 235 transport errors in the target window (232 without slug/market attribution), including a 01:13–02:02 UTC error burst. A timestamp-only scan found a 47m36.946s maximum global receive-message silence. Because the frozen decision says materially incomplete data stop at feed feasibility, do not score this run or treat its existing early summary as complete. Keep the read-only capture running and preserve raw rows.
- Weather fixed-time run: preserve as protocol-deviation research material; it does not match the frozen 10-city local-noon schedule. See the local deviation note.
- New distinct lead: forecast-to-bracket value-taking using The Numbers’ dated Friday-morning domestic weekend forecast and Polymarket’s exact gross bins. A local precommit freezes a simple residual model and a future four-week paper cohort. No odds/result screen has been run. First gate is archive coverage and chronological calibration; no live orders.

## Deep-book scorer integrity correction

The frozen replay was changed before reading candidate-window outcomes: stable event-time sort now preserves original JSONL order for equal timestamps; malformed/non-finite/out-of-range price changes invalidate reconstruction; invalid execution sides return unavailable; malformed snapshots fail closed. Six synthetic tests pass, and both scorer/test files compile.

Local artifacts:
- `research_platform/cycles/20261130_sweep_refill_resilience_fade/DEEP_BOOK_WITHDRAWAL_FEED_FEASIBILITY_INTERIM_20261201T0307Z.md`
- `research_platform/cycles/20261130_sweep_refill_resilience_fade/DEEP_BOOK_WITHDRAWAL_AMENDMENT_20261201T0255Z.md`
- `research_platform/cycles/20261130_sweep_refill_resilience_fade/DEEP_BOOK_WITHDRAWAL_AMENDMENT_20261201T0302Z.md`
- `research_platform/cycles/20261130_sweep_refill_resilience_fade/DEEP_BOOK_WITHDRAWAL_AMENDMENT_20261201T0312Z.md`
- `research_platform/cycles/20261130_sweep_refill_resilience_fade/test_score_deep_book_withdrawal.py`
- `research_platform/cycles/20261130_weather_favorite_no_fixedtime_forward/PROTOCOL_DEVIATION_20261201.md`
- `research_platform/analysis/box_office_opening_weekend_nowcast_scout_20261130/FORECAST_BRACKET_VALUE_PRECOMMIT.md`

No live orders, account endpoints, or protected holdouts were used.
