# NFL top-three book-imbalance screen — 2026-12-01

**Decision: reject this exact rule for this cohort.** The frozen ±0.60 top-three-level imbalance strategy produced 35 completed five-share historical quote round trips over 25 markets and six pre-cutoff dates. Gross P&L was -$1.0050, 5% fee stress was $3.0984, and net was **-$4.1034 (-$0.1172/trade)**. The first three dates were -$2.3033 over 19 trades; the last three were -$1.8002 over 16. Both halves fail the frozen positive-net screen.

The dataset was the exact 44-market allowlist (21,849,235 rows). The scorer excluded `winning_outcome`, used 250 ms modeled entry/exit latency, five-share depth walks, 5% fee stress, two-second freshness, and no overlapping positions. This is an exploratory historical quote replay, not actual fill evidence and not proof that every imbalance strategy is unusable. No live orders, account endpoints, or holdouts were used.

Adversarial review caught a v1 event-selection bug. V1 is preserved as provisional. R2 selects the earliest PMData receive-time update after latency. R2 has the same 35 decisions and no differences in entry/exit times, notionals, or net P&L. Six unit tests pass.

Integrity caveat: the old local `SHA256SUMS` policy digest was stale. The discrepancy is documented; R2's exact policy/code/input hashes and all source file digests are pinned in the local pre-score freeze and post-run manifest. Do not tune on these six dates; continue with independent, preregistered candidates.
