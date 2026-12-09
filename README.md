# The Cost of Memory

Master 2 EIT Data Science, University of Rennes, 2026–27.

This project measures how Delta Lake storage and query latency change as a table
accumulates versions. The Block 1 benchmark uses Spark, Delta Lake and the
S3-compatible Silo service in Docker Compose.

- `src/benchmark.py` runs the workloads and saves one CSV per run.
- `src/plot_results.py` turns the two comparison CSVs into charts.
- `data/tpch/sf1/` holds the input data. `results/` holds measurements and plots.

## Completed comparison

- [Storage plot](results/workload-storage.png) and [Q22 latency plot](results/workload-latency.png)
- [Insert-heavy CSV](results/baseline-append50-20261120-163848.csv) and [update-heavy CSV](results/baseline-update50-20261120-163848.csv)

## Setup

Start Docker Desktop in Linux-container mode. Put TPC-H SF1
`customer.parquet` and `orders.parquet` in `data/tpch/sf1/`. The benchmark
uses both datasets as inputs.
The first run may need internet access for container images and Spark packages.

From PowerShell in the repository folder:

```powershell
docker compose up -d minio minio-init
```

Each run saves a table at `s3a://lakehouse/experiments/baseline-<run-id>` and
a CSV at `results/baseline-<run-id>.csv`. Use a fresh ID when rerunning.
Deleting a CSV leaves its Delta table in MinIO, so the old ID stays taken.

## Compare two 50-version workloads

Run these commands sequentially so the jobs do not compete for CPU or disk.
Both jobs start with the same SF1 customer snapshot and use seed 42 and 250
affected rows per commit. Version 0 is the initial load, followed by 50
workload commits. Each workload uses the same two operations in a 4:1 ratio.

```powershell
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$appendRun = "append50-$stamp"
$updateRun = "update50-$stamp"

docker compose run --rm spark /workspace/src/benchmark.py --run-id $appendRun --profile append-heavy --versions 50 --batch-rows 250 --seed 42 --measure-every 10 --queries q22 --repeats 3
docker compose run --rm spark /workspace/src/benchmark.py --run-id $updateRun --profile update-heavy --versions 50 --batch-rows 250 --seed 42 --measure-every 10 --queries q22 --repeats 3
python src/plot_results.py "results/baseline-$appendRun.csv" "results/baseline-$updateRun.csv"
```

The plotting command uses matplotlib on the host and writes
`results/workload-storage.png` and `results/workload-latency.png`.
Add `--preview` to that command while the runs are in progress to plot the
completed checkpoints. Preview filenames end in `-preview.png`.
The CSV records all 51 steps. Storage and latency cells are filled at
versions 0, 10, 20, 30, 40 and 50. Each checkpoint times Q22 independently
against the latest snapshot and version 0. The runner reads actual affected
row counts from the Delta commit log and checks them against the batch size.

## Workload and measurements

Version 0 is a copy of the customer Parquet data. The runner picks customer
keys using a hash of the seed and commit number. Inserts copy source customers
with fresh keys, updates add one to selected account balances, and deletes
remove selected customers from the current version.

| Profile | Repeating operation sequence |
|---|---|
| mixed | insert, update, delete |
| append-heavy | insert, insert, insert, insert, update |
| update-heavy | update, update, update, update, insert |

Each CSV row reports the operation, affected rows, and current row count.
Measured checkpoints also include physical data file count and bytes, total
stored bytes, and Delta log bytes and file count.
Checkpoint bytes are included in log bytes and also reported separately.
Physical data metrics include Parquet files from older versions while they
remain in storage.

The default queries are TPC-H Q13 and Q22 with fixed parameters. They use
the changing Delta customer table and the unchanged orders Parquet data.
The runner executes each query on the latest snapshot and version 0. It
records median elapsed milliseconds, including snapshot access, SQL planning,
execution and result collection, after one untimed warmup per snapshot and
query. Timings describe this local setup and workload.

For comparisons, use the same source files, seed, batch size, commit count
and query repetitions across profiles. Record the host CPU, allocated RAM,
disk, Docker version and container image digests with your measurements.
Docker Compose specifies Spark 3.5.9, Delta Spark 3.3.2 and Hadoop AWS 3.3.4.

## Block 1 test environment

The 20 November 2026 runs used Docker Engine 29.9.2 and Compose 5.6.1 on
Windows with a WSL2 Linux engine. The host CPU was an AMD Ryzen 7 7735HS.
Docker reported 16 logical CPUs and 7.38 GiB of RAM. Spark ran with
`local[2]`, a 2 GiB driver heap, four shuffle partitions and Java 17.0.19.

| Image | SHA-256 digest |
|---|---|
| apache/spark | `f3d6eaa8bab8ec2e38f3c3918a5b2f8b253c95bcb19f9e87ad0e0cdacf9df2d5` |
| pgsty/silo | `7bb2aff6b89efe1cb1303c10fc21d579447434ed06649ac9ec05a5e2dbf30ad7` |

| Input | Rows | SHA-256 checksum |
|---|---:|---|
| customer.parquet | 150,000 | `65a93959e8cd5925b19538c74cb5d09535f9a45e14990e5fe802bdec9b3b71f2` |
| orders.parquet | 1,500,000 | `135b0ca7e786dc256ba05fd9aa4f6728451bdbf02dff831af038fbbe9e5750dc` |

The baseline does not run VACUUM or compaction. Stop the stack with
`docker compose down` to keep the stored results. The S3 console is on
`http://localhost:9001`.

## Research follow-up

For the Block 1 reading:

- Delta Lake explains how the transaction log defines a snapshot, how
  checkpoints speed up log reconstruction, and how version-based time travel
  can read previous snapshots. This motivates measuring metadata separately
  from data files. [Delta Lake, PVLDB 2020](https://www.vldb.org/pvldb/vol13/p3411-armbrust.pdf)
- The Lakehouse paper argues that open formats such as Parquet can support
  warehouse-style data management and direct access for analytics. In this
  project Spark handles computation, Silo stores the objects, and Delta Lake
  supplies the transactional table layer. [Lakehouse, CIDR 2021](https://people.eecs.berkeley.edu/~matei/papers/2021/cidr_lakehouse.pdf)

For Block 2, test retention and compaction on separate experiments. Track
which versions actually remain readable, measure maintenance duration, and
estimate monthly storage and request costs from public object-store pricing.
