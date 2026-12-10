# Source notes

I start with [benchmark.py](benchmark.py). It loads the data, runs one
change per version, and writes the CSV.

- [workload.py](workload.py) picks rows and changes them.
- [queries.py](queries.py) holds Q13 and Q22.
- [measurements.py](measurements.py) counts files and times the queries.
- [block2.py](block2.py) tests compaction and retention.

The plot scripts are under [analysis](../analysis/).
