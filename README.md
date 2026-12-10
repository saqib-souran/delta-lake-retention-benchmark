# The Cost of Memory — working draft

I am testing what happens when Delta Lake keeps old versions of a table.
The experiment uses Spark, Docker and two TPC-H tables.

## Work so far

- Block 1 compares inserts and updates while keeping the old files.
- Block 2 tries VACUUM and compaction and checks which versions still work.
- Still to write up: why query times vary and what the results mean for retention settings.

## Files I use

- [Benchmark code](src/benchmark.py) and [Block 2 code](src/block2.py)
- [Run commands](REPRODUCE.md)
- [Results and working notes](results/README.md)
- [Presentation draft](https://saqib-souran.github.io/delta-lake-retention-benchmark/)
