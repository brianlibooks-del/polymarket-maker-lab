# NFL underdog schedule denominator snapshot — 2026-12-08

## Result

Built a provisional, source-hashed JSONL census for the frozen Nov. 21, 2026–Jan. 31, 2027 window from the captured official NFL schedule release PDF and NFL.com future-week pages. It contains 121 regular-season game rows:

| Status at snapshot | Rows |
|---|---:|
| Past kickoff; quote slot marked missed, no backfill | 42 |
| Future fixed kickoff | 55 |
| Future date/time TBD | 24 |
| **Total regular-season rows** | **121** |

The historical rows have deterministic local schedule keys; future NFL.com rows retain their official game-card UUIDs. The Chiefs–Bengals Dec. 13 revision is recorded append-only (4:25 PM ET → 1:00 PM ET) with the Dec. 1 NFL change notice hash.

## Still provisional

This is not the final denominator for the full observation window. The 24 TBD regular-season kickoffs need official dated revisions, and future postseason matchups/kickoffs have not been announced. Every row's Polymarket market mapping is still `not_reviewed`; no market metadata, prices, outcomes, account data, or orders were accessed. Therefore no CLOB quote runner is eligible to run yet.

The snapshot is an input census only, not a replacement for the frozen runner manifest or final scorer denominator. Keep schedule changes append-only and preserve each missed slot.

## Local reproduction

In the local workspace, regenerate on macOS with Swift/PDFKit and Python 3:

```sh
python3 build_schedule_denominator_snapshot.py
```

The local builder verifies every captured source against its manifest, extracts Weeks 11–13 from PDF pages 11–13, parses NFL.com Week 14–18 game cards, and asserts 121 rows with status counts 42/55/24. The compact CSV, manifest, and this report are published here. The builder and captured raw source files remain in the local workspace; the GitHub copy is not self-reproducing without retrieving the source URLs and checking their hashes against the manifest. Local outputs:

- `SCHEDULE_DENOMINATOR_SNAPSHOT_20261208.jsonl`
- `SCHEDULE_DENOMINATOR_SNAPSHOT_20261208.csv` (compact checkpoint copy)
- `SCHEDULE_DENOMINATOR_SNAPSHOT_20261208_MANIFEST.json`

Snapshot JSONL SHA-256: `bf967b9b273325554b4e49deb313e0bab60c3ed610acbdb07144dd27cbdd8f51`.
Compact CSV SHA-256: `f7efb6c6651105289031706b27f8892a9493de46dc492b6b1941f75a966967a3`.
