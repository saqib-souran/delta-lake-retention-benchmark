# Full experiment commands

Run the PowerShell commands from the repository root. Start Docker Desktop
in Linux-container mode. Install Python and matplotlib on the host for
plotting. The provided `customer.parquet` and `orders.parquet` files must be
under `data/tpch/sf1/`.

```powershell
python -m pip install matplotlib==3.11.0
docker compose up -d minio minio-init
```

Spark creates a fresh Delta table for each run. Its CSV goes under `runs/`.
Every run needs a fresh ID because the table lives in Docker storage after
the CSV is created. Open the storage console at <http://localhost:9001>.
For a clean benchmark, run the jobs one at a time.

## 1. Quick live demo

This run loads version 0, inserts ten rows, updates ten rows, and deletes ten
rows. It times Q22 on the latest snapshot and version 0 at each step.

```powershell
$demo = "demo-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
docker compose run --rm spark /workspace/src/benchmark.py --run-id $demo --profile mixed --versions 3 --batch-rows 10 --queries q22 --repeats 1
Import-Csv "runs/block1/baseline-$demo.csv" | Format-Table version,operation,rows_affected,customer_rows
```

The row counts should be 150,000, 150,010, 150,010, and 150,000. In the
console, browse to `lakehouse/experiments/baseline-<run-id>/_delta_log/` and
show the JSON commit for one change.

## 2. Block 1 without expiration

Run each command after the previous run succeeds. The reproduction uses the
same workloads and settings as the saved initial experiment. The current
timer uses paired measurements. The original November run measured the
snapshots in separate batches, so use the next section for a direct
reproduction of the December timing method.

```powershell
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$append = "append50-$stamp"
$update = "update50-$stamp"
docker compose run --rm spark /workspace/src/benchmark.py --run-id $append --profile append-heavy --versions 50 --batch-rows 250 --seed 42 --measure-every 10 --queries q22 --repeats 3
docker compose run --rm spark /workspace/src/benchmark.py --run-id $update --profile update-heavy --versions 50 --batch-rows 250 --seed 42 --measure-every 10 --queries q22 --repeats 3
python analysis/plot_block1.py "runs/block1/baseline-$append.csv" "runs/block1/baseline-$update.csv"
```

This creates storage, file-count, and latency charts under `runs/block1/`.
Use `--preview` on the plot command to see completed checkpoints during a run.

**Repeated latency study.** The script starts three new runs for each
workload. Each checkpoint records five paired timings. It saves the repeated
latency chart under `runs/block1/` after all six trials finish.

```powershell
./scripts/run-repeated-benchmark.ps1
```

## 3. Block 2 retention and compaction

The default study tests eight configurations and both retention policies
on each configuration. It runs 10 workload commits per table and collects
three Q22 timings per readable snapshot tested.

```powershell
$study = "study-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
docker compose run --rm spark /workspace/src/block2.py --run-id $study --versions 10 --repeats 3
python analysis/summarize_block2.py "runs/block2/block2-$study.csv"
```

The summary command creates a chart, cost CSV, and Markdown report beside
the measurements. Zero-hour VACUUM permanently removes obsolete files
inside the new lab tables created by this command. The source Parquet files
and previously created experiment tables stay available.

## 4. Change one setting at a time

| Setting | What to change |
|---|---|
| Workload mix | Block 1 uses `--profile mixed`, `append-heavy`, or `update-heavy`. Block 2 accepts one or both workloads via `--profiles`. |
| Number of commits | Set `--versions`. For Block 1 charts also pass the same `--versions` to the plot command. |
| Checkpoint frequency | Set Block 1's `--measure-every` on the benchmark and plot commands. The final version is always measured. |
| Rows per commit | Change `--batch-rows`. Block 2 also supports `--extra-batch-rows` for a second batch size without compaction. Use 0 to skip it. |
| Customer selection | Set Block 1's `--seed`. When comparing workloads, use the same seed for both. Block 2 uses 42. |
| Timing repetitions | Change `--repeats`. Block 1 also accepts `--queries q13 q22`. The comparison charts use Q22. |
| Compaction targets | Block 2 defaults to `--targets-mib 0 4 16`. Zero means no OPTIMIZE. |
| Retention hours | Block 2 defaults to `--retention-hours 168 0`. Supply two values, longest first. Positive values must be at least 168. Fresh files will usually survive both positive windows. |
| Cost assumptions | Edit the monthly volumes, pricing and exchange-rate constants in [summarize_block2.py](../analysis/summarize_block2.py) and regenerate the summary. |

For a shorter Block 2 comparison, vary one factor while keeping the others
fixed. This example compares no compaction with an 8 MiB target on the
update-heavy workload.

```powershell
$variant = "target-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
docker compose run --rm spark /workspace/src/block2.py --run-id $variant --profiles update-heavy --targets-mib 0 8 --extra-batch-rows 0 --versions 5 --repeats 2
python analysis/summarize_block2.py "runs/block2/block2-$variant.csv"
```

## Rebuild charts from the saved data without Docker

These commands read the saved data and put new copies in `runs/`.

```powershell
$initial = 'results/block1/initial'
$repeated = 'results/block1/repeated'
python analysis/plot_block1.py "$initial/baseline-append50-20261120-163848.csv" "$initial/baseline-update50-20261120-163848.csv"
$appendCsvs = @(Get-ChildItem "$repeated/baseline-append*.csv" | ForEach-Object FullName)
$updateCsvs = @(Get-ChildItem "$repeated/baseline-update*.csv" | ForEach-Object FullName)
python analysis/plot_repeated_latency.py --append @appendCsvs --update @updateCsvs

New-Item -ItemType Directory -Force runs/block2 | Out-Null
Copy-Item -LiteralPath 'results/block2/block2-study-20261209-170206.csv' -Destination 'runs/block2/'
python analysis/summarize_block2.py 'runs/block2/block2-study-20261209-170206.csv'
```
