# Block 2 results

Each configuration used 10 commits on the same TPC-H SF1 customer source.
Each fresh table was measured after a 168-hour VACUUM and then after a zero-hour lab VACUUM.

- Immediate expiration reduced stored bytes by a median of **81.7%** (range 66.3% to 89.9%).
- Version 0 became unreadable in **8 of 8** configurations. Between **1 and 2** snapshots remained readable. A previous snapshot can still be read if its data files are also used by the latest snapshot.

| Compaction configuration | Active files before | Active files after | Mean active file size after (MiB) |
|---|---:|---:|---:|
| Insert-heavy, 250 rows, 16 MiB | 5 | 1 | 12.02 |
| Insert-heavy, 250 rows, 4 MiB | 5 | 2 | 6.01 |
| Update-heavy, 250 rows, 16 MiB | 3 | 1 | 11.90 |
| Update-heavy, 250 rows, 4 MiB | 3 | 3 | 3.97 |

| Configuration | Retention (h) | Stored MB | Readable versions | Latest Q22 (s) | Version 0 Q22 (s) | OPTIMIZE (s) | VACUUM (s) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Insert-heavy, 250 rows, no compaction | 168 | 37.84 | 11 | 1.83 | 3.03 | 0.00 | 28.98 |
| Insert-heavy, 250 rows, no compaction | 0 | 12.77 | 1 | 1.76 | Unavailable | 0.00 | 27.04 |
| Insert-heavy, 250 rows, 16 MiB | 168 | 50.45 | 12 | 1.96 | 2.23 | 1.18 | 24.21 |
| Insert-heavy, 250 rows, 16 MiB | 0 | 12.75 | 1 | 1.36 | Unavailable | 1.18 | 24.20 |
| Insert-heavy, 250 rows, 4 MiB | 168 | 37.97 | 12 | 1.56 | 2.55 | 1.00 | 25.13 |
| Insert-heavy, 250 rows, 4 MiB | 0 | 12.76 | 1 | 1.73 | Unavailable | 1.00 | 23.33 |
| Insert-heavy, 500 rows, no compaction | 168 | 38.36 | 11 | 1.50 | 2.10 | 0.00 | 24.15 |
| Insert-heavy, 500 rows, no compaction | 0 | 12.92 | 1 | 1.49 | Unavailable | 0.00 | 24.30 |
| Update-heavy, 250 rows, no compaction | 168 | 112.24 | 11 | 1.42 | 2.31 | 0.00 | 22.68 |
| Update-heavy, 250 rows, no compaction | 0 | 12.60 | 2 | 1.35 | Unavailable | 0.00 | 22.03 |
| Update-heavy, 250 rows, 16 MiB | 168 | 124.73 | 12 | 1.48 | 2.23 | 1.13 | 25.48 |
| Update-heavy, 250 rows, 16 MiB | 0 | 12.60 | 1 | 1.87 | Unavailable | 1.13 | 25.87 |
| Update-heavy, 250 rows, 4 MiB | 168 | 112.24 | 11 | 1.53 | 3.02 | 0.84 | 28.08 |
| Update-heavy, 250 rows, 4 MiB | 0 | 12.60 | 2 | 1.42 | Unavailable | 0.84 | 25.43 |
| Update-heavy, 500 rows, no compaction | 168 | 112.39 | 11 | 1.84 | 2.15 | 0.00 | 24.79 |
| Update-heavy, 500 rows, no compaction | 0 | 12.66 | 2 | 1.42 | Unavailable | 0.00 | 24.52 |

## Interpretation

Choose a retention window based on how far back readers need to go. The 168-hour trial used fresh data and shows the cost of preserving the tested history. The zero-hour trial shows the space that can be recovered when that history is dispensable.

Use compaction when the active file count justifies a rewrite. Check active file count, query time, and maintenance time together. These trials used one local run per configuration, so latency differences are descriptive.

[Measurements](block2-study-20261209-170206.csv) [Summary chart](block2-study-20261209-170206-summary.png)

[Reproduction commands](../../docs/full-run-reference.md#3-block-2-retention-and-compaction)
