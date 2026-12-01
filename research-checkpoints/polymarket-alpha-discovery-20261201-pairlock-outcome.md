# Pair-lock exploratory screen result — 2026-12-01

This is an exploratory quote diagnostic, not a profitability claim. No orders or account endpoints were used; raw market events and capture status remain unchanged.

## Recorded first-pass result

The completed public-feed capture covers the exact 22:35–03:35 UTC window and all 60 scheduled five-minute starts. It recorded 51 mapped markets and 9 missing mappings. Two mapped markets had metadata outside the frozen pre-start freshness bound, leaving 49 usable first observations and 11 unavailable starts.

On the 49 first observations, five-share Up plus Down displayed ask cost was **$5.05–$5.25** (mean **$5.0828**, median **$5.05**) against $5 gross settlement payout. Raw margin was **−$0.05 to −$0.25** (mean **−$0.0828**). **Zero** showed positive pre-fee quote margin. One-tick costs were $5.15–$5.35 and two-tick costs $5.25–$5.45.

No market-specific fee metadata was captured, so net economics are unavailable. Displayed depth does not establish fills. The 11 unavailable starts prevent a full 60-market conclusion. The exact rule has no promising quote lead in the evaluable subset.

## Integrity and limitations

- Capture status matches the exact frozen window and completed at 03:35:05 UTC; 254 feed errors were recorded. Orders submitted: 0; account endpoints: 0.
- Timestamp-only audit found four backward steps, maximum 53ms; no fixed decision cut fell inside the uncertainty intervals, including endpoints.
- Event-schema audit found only the expected CLOB types and no malformed relevant asset fields.
- A post-score code review found general replay guard gaps and the generated summary referenced the older amendment hash. The source/status checks indicate these did not affect this sample's observed no-edge diagnostic, but provenance is not clean enough to call it a confirmatory result or rerun this already-viewed segment.
- The scorer was hardened and now passes nine synthetic tests plus compilation; those changes were not run on these capture data.

Keep live orders off and preserve the full data. A new assessment needs a fresh precommitted window and market-specific fees, with monotonic receive timing and explicit partial-fill/one-leg treatment.
