"""Count stored files and time queries on two snapshots."""

from statistics import median
from time import perf_counter


def file_metrics(filesystem, table_path):
    # Count stored files, including files that older versions still use.
    metrics = {
        "stored_bytes": 0,
        "data_bytes": 0,
        "data_files": 0,
        "log_bytes": 0,
        "log_files": 0,
        "checkpoint_bytes": 0,
    }
    files = filesystem.listFiles(table_path, True)
    log_prefix = table_path.toUri().getPath().rstrip("/") + "/_delta_log/"
    while files.hasNext():
        file = files.next()
        path = file.getPath()
        size = file.getLen()
        metrics["stored_bytes"] += size
        if path.toUri().getPath().startswith(log_prefix):
            metrics["log_bytes"] += size
            metrics["log_files"] += 1
            if ".checkpoint." in path.getName():
                metrics["checkpoint_bytes"] += size
        elif path.getName().endswith(".parquet"):
            metrics["data_files"] += 1
            metrics["data_bytes"] += size
    return metrics


def query_timings(spark, path, query, repeats):
    def time_snapshot(snapshot):
        start = perf_counter()
        reader = spark.read.format("delta")
        if snapshot == "version_0":
            reader = reader.option("versionAsOf", 0)
        reader.load(path).createOrReplaceTempView("customers")
        spark.sql(query).collect()
        return (perf_counter() - start) * 1000

    snapshots = ("current", "version_0")
    timings = {snapshot: [] for snapshot in snapshots}
    # Warm up both snapshots. Alternate which snapshot goes first in each pair.
    for snapshot in snapshots:
        time_snapshot(snapshot)
    for attempt in range(repeats):
        order = snapshots if attempt % 2 == 0 else snapshots[::-1]
        for snapshot in order:
            timings[snapshot].append(time_snapshot(snapshot))

    metrics = {}
    for snapshot, samples in timings.items():
        metrics[f"{snapshot}_ms"] = round(median(samples), 3)
        metrics[f"{snapshot}_samples_ms"] = " ".join(f"{sample:.3f}" for sample in samples)
    ratios = [current / reference for current, reference in zip(
        timings["current"], timings["version_0"]
    )]
    metrics["paired_ratio"] = round(median(ratios), 4)
    return metrics
