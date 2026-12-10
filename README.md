# The Cost of Memory

Delta Lake retention and time travel case study, Master 2 EIT Data Science,
Université de Rennes, 2026–27.

**Research question:** How much does it cost to keep old table versions, and
what happens to storage, query time, and time travel when old files are removed?

| I want to… | Start here |
|---|---|
| See the findings and charts | [Results guide](results/README.md) |
| Walk through the study in a browser | [Presentation website](index.html) |
| Run a demo, rerun a block, or change settings | [Reproduction guide](REPRODUCE.md) |
| Understand the design and measurements | [Experiment design](docs/experiment-design.md) |
| Read or explain the code | [Source guide](src/README.md) |
| Read the one-page progress handout | [Block 1 progress PDF](reports/block1/block-1-progress.pdf) |

Spark reads two TPC-H SF1 input tables from `data/tpch/sf1/`. It writes Delta
tables to a local S3-compatible service in Docker Compose. Block 1 measures
the cost of keeping history as versions accumulate. Block 2 compares two
retention settings and checks which snapshots can still be read.

```text
src/          Spark experiments and shared helpers
analysis/     Make charts and estimate monthly costs from CSVs
scripts/      PowerShell runner for the repeated latency experiment
data/         Original TPC-H Parquet inputs
results/      Saved study data, charts, and findings
reports/      Progress handout
runs/         New output on this machine, ignored by Git
```

The measured studies and reproduction commands are available here. The
research-paper-format LaTeX report and oral presentation are separate final
submission deliverables.
