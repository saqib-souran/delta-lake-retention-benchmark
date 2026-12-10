# Source code guide

Read [benchmark.py](benchmark.py) first. It loads the data, creates version
0, applies one batch per version, and writes the CSV. At a checkpoint it
calls the measurement helpers.

| File | Job |
|---|---|
| [benchmark.py](benchmark.py) | Runs Block 1. Keeps all history. |
| [workload.py](workload.py) | Chooses customer rows and applies an insert, update, or delete. Checks how many rows Delta changed. |
| [queries.py](queries.py) | Holds the SQL. Q13 counts customers by order count. Q22 groups high-balance customers with no orders by phone country code. |
| [measurements.py](measurements.py) | Counts stored objects and times the latest snapshot and version 0. |
| [block2.py](block2.py) | Reuses the workload helpers, then runs OPTIMIZE and VACUUM and checks time travel. |

The plotting scripts are in [analysis](../analysis/). They read CSV files
on the host and do not start Spark.
