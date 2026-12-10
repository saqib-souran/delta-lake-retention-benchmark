# Run a quick demo

Start Docker Desktop and open PowerShell in the project folder.

```powershell
docker compose up -d minio minio-init
```

Pick a fresh name for each run. For example, use `demo01` the first time and
`demo02` the next time.

```powershell
docker compose run --rm spark /workspace/src/benchmark.py --run-id demo01 --versions 3 --batch-rows 10 --queries q22 --repeats 1
```

The demo loads the customer table, inserts 10 rows, updates 10 rows, and
deletes 10 rows. Open `runs/block1/baseline-demo01.csv` to see what happened.

For the longer experiments or to rebuild the graphs, see the
[full run commands](docs/full-run-reference.md).
