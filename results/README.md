# Results notes — draft

## Block 1 — Keep history

At version 50, the insert-heavy run used **141.3 MB** and had **62 Parquet
files**. The update-heavy run used **513.0 MB** and had **92 files**. Both
started at about 12.4 MB.

- [Storage plot](block1/initial/workload-storage.png) and [file-count plot](block1/initial/workload-files.png)
- [Insert-heavy CSV](block1/initial/baseline-append50-20261120-163848.csv) and [update-heavy CSV](block1/initial/baseline-update50-20261120-163848.csv)
- [First latency plot](block1/initial/workload-latency.png) and [repeated latency plot](block1/repeated/workload-latency-repeated.png)
- [Repeated-run CSVs](block1/repeated/)

Q22 time varied across checkpoints. At version 50, the latest snapshot
was faster in all six trials. The timing includes opening the snapshot.
Open question for the write-up: how much of the gap comes from opening
the snapshot?

## Block 2 — Expire history and compact files

Zero-hour VACUUM saved a median of **81.7%** of storage in the lab. Version
0 became unreadable in all eight configurations. Compaction reduced the
active file count, and query times varied.

- [Comparison plot](block2/block2-study-20261209-170206-summary.png)
- [Measurements](block2/block2-study-20261209-170206.csv)
- [Full experiment table](block2/block2-study-20261209-170206-report.md)
- [Experiment design](../docs/experiment-design.md) and [run commands](../REPRODUCE.md)

Still to write up: how the lab comparison applies to real retention policies.
Monthly cost estimation is a [next task](../docs/experiment-design.md#next-task-monthly-cost-estimation).
