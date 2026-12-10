# Results guide

Start with the three charts in Block 1 and the comparison chart in Block 2.
The CSVs contain the measured values behind them. New experiments write to
`runs/` so these files can be reviewed and reproduced.

## Block 1 — Keep history

Both workloads started at about **12.4 MB**. By version 50, the insert-heavy
run used **141.3 MB** and had **62 Parquet files**. The update-heavy run used
**513.0 MB** and had **92 Parquet files**. Updating a batch can rewrite larger
files than inserting a batch. Those older files still occupy space while
the table keeps history.

- [Storage growth](block1/initial/workload-storage.png)
- [Data file count](block1/initial/workload-files.png)
- [Initial Q22 latency](block1/initial/workload-latency.png)
- [Initial insert-heavy CSV](block1/initial/baseline-append50-20261120-163848.csv)
  and [initial update-heavy CSV](block1/initial/baseline-update50-20261120-163848.csv)

The [repeated latency chart](block1/repeated/workload-latency-repeated.png)
shows three runs per workload. Timing varied across checkpoints. At version
50, Q22 on the latest snapshot took **50–72%** as long as on version 0 in
these six trials. The timer covers snapshot access and query execution.
The experiment does not isolate which part caused the gap.

[Repeated-run CSVs](block1/repeated/)

## Block 2 — Expire history and compact files

Zero-hour VACUUM reduced storage by a median of **81.7%** across eight
configurations. Version 0 became unreadable in all eight, while one or two
snapshots remained readable. The 16 MiB OPTIMIZE target reduced both
workloads to one active file. Q22 latency did not improve consistently after
maintenance. The estimated monthly storage and request cost was
**€0.039–€0.061** under the modeled workload.

- [Full findings and per-configuration table](block2/block2-study-20261209-170206-report.md)
- [Storage, readability, Q22, and VACUUM chart](block2/block2-study-20261209-170206-summary.png)
- [Measured CSV](block2/block2-study-20261209-170206.csv)
- [Cost estimate CSV](block2/block2-study-20261209-170206-cost.csv)

The seven-day policy was tested on fresh data and represents preserved
history. The zero-hour setting is an isolated lab comparison. The Block 2
latency results come from one run per configuration. See the [experiment
design](../docs/experiment-design.md) for what each metric covers.
