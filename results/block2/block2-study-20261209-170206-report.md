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

| Configuration | Retention (h) | Stored MB | Readable versions | Latest Q22 (s) | Version 0 Q22 (s) | OPTIMIZE (s) | VACUUM (s) | Estimated EUR/month |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Insert-heavy, 250 rows, no compaction | 168 | 37.84 | 11 | 1.83 | 3.03 | 0.00 | 28.98 | 0.06080 |
| Insert-heavy, 250 rows, no compaction | 0 | 12.77 | 1 | 1.76 | Unavailable | 0.00 | 27.04 | 0.06059 |
| Insert-heavy, 250 rows, 16 MiB | 168 | 50.45 | 12 | 1.96 | 2.23 | 1.18 | 24.21 | 0.03911 |
| Insert-heavy, 250 rows, 16 MiB | 0 | 12.75 | 1 | 1.36 | Unavailable | 1.18 | 24.20 | 0.03875 |
| Insert-heavy, 250 rows, 4 MiB | 168 | 37.97 | 12 | 1.56 | 2.55 | 1.00 | 25.13 | 0.04586 |
| Insert-heavy, 250 rows, 4 MiB | 0 | 12.76 | 1 | 1.73 | Unavailable | 1.00 | 23.33 | 0.04573 |
| Insert-heavy, 500 rows, no compaction | 168 | 38.36 | 11 | 1.50 | 2.10 | 0.00 | 24.15 | 0.04569 |
| Insert-heavy, 500 rows, no compaction | 0 | 12.92 | 1 | 1.49 | Unavailable | 0.00 | 24.30 | 0.04553 |
| Update-heavy, 250 rows, no compaction | 168 | 112.24 | 11 | 1.42 | 2.31 | 0.00 | 22.68 | 0.04990 |
| Update-heavy, 250 rows, no compaction | 0 | 12.60 | 2 | 1.35 | Unavailable | 0.00 | 22.03 | 0.04837 |
| Update-heavy, 250 rows, 16 MiB | 168 | 124.73 | 12 | 1.48 | 2.23 | 1.13 | 25.48 | 0.04110 |
| Update-heavy, 250 rows, 16 MiB | 0 | 12.60 | 1 | 1.87 | Unavailable | 1.13 | 25.87 | 0.03938 |
| Update-heavy, 250 rows, 4 MiB | 168 | 112.24 | 11 | 1.53 | 3.02 | 0.84 | 28.08 | 0.04994 |
| Update-heavy, 250 rows, 4 MiB | 0 | 12.60 | 2 | 1.42 | Unavailable | 0.84 | 25.43 | 0.04841 |
| Update-heavy, 500 rows, no compaction | 168 | 112.39 | 11 | 1.84 | 2.15 | 0.00 | 24.79 | 0.04990 |
| Update-heavy, 500 rows, no compaction | 0 | 12.66 | 2 | 1.42 | Unavailable | 0.00 | 24.52 | 0.04837 |

## Interpretation

Choose a retention window based on how far back readers need to go. The 168-hour trial used fresh data and shows the cost of preserving the tested history. The zero-hour trial shows the space that can be recovered when that history is dispensable.

Use compaction when the active file count justifies a rewrite. Check active file count, query time, and maintenance time together. These trials used one local run per configuration, so latency differences are descriptive.

The cost model uses the stored footprint at the end of each run, 30 commits, 1,000 current queries and four maintenance cycles per month. Connector read opens approximate GET requests. The query times describe the local Spark setup.

[Measurements](block2-study-20261209-170206.csv) [Summary chart](block2-study-20261209-170206-summary.png) [Cost model](block2-study-20261209-170206-cost.csv)

[Reproduction commands and pricing assumptions](../../docs/full-run-reference.md#3-block-2-retention-and-compaction)
