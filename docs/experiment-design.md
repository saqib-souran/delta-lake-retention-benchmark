# Experiment design

## What the assignment asks for

The assignment brief, *Topic 1 — The Cost of Memory*, asks for a local
containerized lakehouse benchmark, the cost of retaining table history,
and a comparison of retention, workload, and compaction policies. Slide 7
lists the measurements. Slides 8–10 describe the trade-offs and final
deliverables.

| Requirement | Where to find it |
|---|---|
| Docker, Spark, Delta Lake, and S3-compatible storage | [Compose configuration](../docker-compose.yml) |
| Repeatable inserts, updates, and deletes on TPC-H SF1 | [Workload code](../src/workload.py) and [commands](../REPRODUCE.md) |
| Storage, file count, log and checkpoint size, latest and historical query time | [Block 1 results](../results/README.md#block-1--keep-history) |
| Retention, workload intensity, file-size targets, and maintenance times | [Block 2 results](../results/README.md#block-2--expire-history-and-compact-files) |
| Cost estimate for storage and requests | [Cost model](#monthly-cost-model) |
| Final research paper and oral presentation | About eight pages in LaTeX and a separate presentation, per the assignment |

## Block 1

Both profiles start from the same 150,000-customer snapshot, version 0.
Each run commits 50 changes of 250 rows using seed 42. Insert-heavy runs
40 inserts and 10 updates. Update-heavy reverses the mix. The mixed demo
cycles through insert, update, and delete. Spark keeps the orders file
fixed throughout.

Each commit records the operation and actual affected rows from the Delta
log. At versions 0, 10, 20, 30, 40, and 50, the benchmark measures stored
bytes, Parquet file count, and log bytes including checkpoints. Q22 is
timed against the latest snapshot and version 0. The timer includes opening
the snapshot, planning, and collecting the query result.

The initial series used three timed executions per snapshot after one
warm-up. The repeated series used five timed pairs after a warm-up for each
snapshot, alternated which snapshot ran first in each pair, and repeated
each workload three times. The filled area on the repeated chart shows
the minimum and maximum of the trial results. The latest/version-0 ratio
shows the typical relative time within a pair. A ratio of 1 means equal.

## Block 2

Each configuration starts with eight initial data partitions and runs ten
workload commits. The default matrix compares both workload mixes with
250 rows per batch under no compaction, 4 MiB OPTIMIZE, and 16 MiB OPTIMIZE.
Each mix also has a 500-row, no-compaction run. Batch size changes how many
rows are touched per commit while the number of commits stays fixed.

On each isolated table, run VACUUM with 168 hours of retention, record the
results, then run zero-hour VACUUM and measure again. The longer window
keeps history on these fresh tables. Zero hours tests immediate removal
in the lab. For each historical snapshot, check its referenced Parquet files
and scan the data if all files are present. A log entry can remain visible
after some of the data files it needs are removed.

Record stored bytes, active files before and after compaction, readable
versions, maintenance duration, and median Q22 latency. Measure version 0
only while it is readable. Compare target sizes with actual output file
counts and sizes. The study has one run per configuration, so the latency
findings are descriptive. A short lab run compares retention endpoints and
cannot measure the behavior of files that actually aged for seven days.

## Monthly cost model

The model assumes 30 workload commits, 1,000 current queries, and four
maintenance cycles per month. It combines the final measured footprint
with S3A counters from writes, queries, OPTIMIZE, and VACUUM. Read opens
approximate GET requests. It uses USD 0.023 per GiB-month, USD 0.005 per
1,000 PUT/LIST, USD 0.0004 per 1,000 GET/HEAD, and USD 1.0846 per EUR.
The estimate covers object storage and requests. Compute, transfer, and
taxes are outside the model. [AWS S3 pricing](https://aws.amazon.com/s3/pricing/)
[ECB rates, 8 December 2026](https://www.ecb.europa.eu/stats/shared/pdf/eurofxref.pdf)

## Recorded environment

The November baseline used an AMD Ryzen 7 7735HS host, Docker Engine 29.9.2,
Compose 5.6.1 and a WSL2 Linux engine with 7.38 GiB of RAM visible to Docker.
Spark used `local[2]`, a 2 GiB driver heap, Java 17.0.19, Spark 3.5.9,
Delta Spark 3.3.2 and Hadoop AWS 3.3.4.

| Input | Rows | SHA-256 |
|---|---:|---|
| customer.parquet | 150,000 | `65a93959e8cd5925b19538c74cb5d09535f9a45e14990e5fe802bdec9b3b71f2` |
| orders.parquet | 1,500,000 | `135b0ca7e786dc256ba05fd9aa4f6728451bdbf02dff831af038fbbe9e5750dc` |
| Spark image | | `f3d6eaa8bab8ec2e38f3c3918a5b2f8b253c95bcb19f9e87ad0e0cdacf9df2d5` |
| Silo image | | `7bb2aff6b89efe1cb1303c10fc21d579447434ed06649ac9ec05a5e2dbf30ad7` |

## Assigned reading

- The Delta Lake paper explains transactions, log checkpoints, and how
  readers open historical snapshots. [Delta Lake, PVLDB 2020](https://www.vldb.org/pvldb/vol13/p3411-armbrust.pdf)
- The Lakehouse paper explains the architecture built around open data
  formats and transactional tables on object storage. [Lakehouse, CIDR 2021](https://people.eecs.berkeley.edu/~matei/papers/2021/cidr_lakehouse.pdf)
- LST-Bench describes benchmarking table formats under real workloads.
  [LST-Bench, PACMMOD 2024](https://doi.org/10.1145/3639314)
