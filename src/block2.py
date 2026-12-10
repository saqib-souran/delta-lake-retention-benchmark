"""Compare retention and compaction on isolated Delta tables."""

import argparse
import csv
import re
from pathlib import Path
from statistics import median
from time import perf_counter
from types import SimpleNamespace

from measurements import file_metrics
from queries import QUERIES
from workload import PROFILES, apply_change, checked_rows


REQUEST_STATS = {
    "list": ("OBJECT_LIST_REQUEST", "OBJECT_CONTINUE_LIST_REQUESTS"),
    "put": ("OBJECT_PUT_REQUESTS",),
    "head": ("OBJECT_METADATA_REQUESTS",),
    "read_open": ("STREAM_READ_OPENED",),
}


def counters(spark, filesystem):
    statistics = spark._jvm.org.apache.hadoop.fs.s3a.Statistic
    counts = filesystem.getIOStatistics().counters()
    return {
        group: sum(int(counts.get(getattr(statistics, name).getSymbol())) for name in names)
        for group, names in REQUEST_STATS.items()
    }


def measure(spark, filesystem, label, action):
    before = counters(spark, filesystem)
    start = perf_counter()
    value = action()
    seconds = perf_counter() - start
    after = counters(spark, filesystem)
    metrics = {f"{label}_seconds": round(seconds, 4)}
    for key in before:
        metrics[f"{label}_{key}"] = after[key] - before[key]
    return value, metrics


def query(spark, path, version=None):
    reader = spark.read.format("delta")
    if version is not None:
        reader = reader.option("versionAsOf", version)
    reader.load(path).createOrReplaceTempView("customers")
    return spark.sql(QUERIES["q22"]).collect()


def scan_versions(spark, filesystem, path, expected_rows):
    from pyspark.sql import functions as F

    readable = []
    missing = []
    for version, count in enumerate(expected_rows):
        snapshot = spark.read.format("delta").option("versionAsOf", version).load(path)
        # A missing data file makes the full snapshot unreadable.
        if any(not filesystem.exists(spark._jvm.org.apache.hadoop.fs.Path(file))
               for file in snapshot.inputFiles()):
            missing.append(version)
            continue
        # Force Spark to read data, since a plain count can use log statistics.
        result = snapshot.agg(F.count("*"), F.sum("c_acctbal")).first()
        if result[0] != count or result[1] is None:
            raise RuntimeError(f"Unexpected data in version {version} of {path}")
        readable.append(version)
    return readable, missing


def test_scenario(spark, args, source, source_rows, max_key, profile, batch_rows, target_mib):
    from delta.tables import DeltaTable

    name = f"{profile}-{batch_rows}-{target_mib}mib"
    path = f"s3a://lakehouse/experiments/block2-{args.run_id}/{name}"
    table_path = spark._jvm.org.apache.hadoop.fs.Path(path)
    filesystem = table_path.getFileSystem(spark.sparkContext._jsc.hadoopConfiguration())
    if filesystem.exists(table_path):
        raise FileExistsError(path)
    source.repartition(8, "c_custkey").write.format("delta").mode("errorifexists").save(path)
    table = DeltaTable.forPath(spark, path)
    expected_rows = [source_rows]
    workload = SimpleNamespace(seed=42, batch_rows=batch_rows)

    def write_changes():
        for version in range(1, args.versions + 1):
            operations = PROFILES[profile]
            operation = operations[(version - 1) % len(operations)]
            apply_change(table, source, path, operation, version, max_key, workload)
            affected = checked_rows(table, version, operation, batch_rows)
            expected_rows.append(expected_rows[-1] + (affected if operation == "insert" else 0))

    _, writes = measure(spark, filesystem, "writes", write_changes)
    before_optimize = file_metrics(filesystem, table_path)
    files_before = len(table.toDF().inputFiles())

    if target_mib:
        target = target_mib * 1024**2
        spark.conf.set("spark.databricks.delta.optimize.minFileSize", target)
        spark.conf.set("spark.databricks.delta.optimize.maxFileSize", target)
        _, optimize = measure(spark, filesystem, "optimize",
                              lambda: table.optimize().executeCompaction().collect())
    else:
        optimize = {"optimize_seconds": 0, **{f"optimize_{key}": 0 for key in REQUEST_STATS}}

    latest = table.history(1).first().version
    if latest > args.versions:
        expected_rows.append(expected_rows[-1])
    if latest != len(expected_rows) - 1:
        raise RuntimeError(f"Unexpected number of compaction commits in {path}")
    detail = table.detail().select("numFiles", "sizeInBytes").first()
    files_after = detail.numFiles

    for hours in args.retention_hours:
        print(f"{name}: testing VACUUM {hours} hours", flush=True)
        safety = "spark.databricks.delta.retentionDurationCheck.enabled"
        # Only the fresh table created by this scenario is used for zero-hour VACUUM.
        if hours == 0:
            spark.conf.set(safety, "false")
        try:
            _, vacuum = measure(spark, filesystem, "vacuum", lambda: table.vacuum(hours).collect())
        finally:
            spark.conf.set(safety, "true")

        metrics = file_metrics(filesystem, table_path)
        readable, missing = scan_versions(spark, filesystem, path, expected_rows)
        if latest not in readable or (hours > 0 and missing):
            raise RuntimeError(f"Unexpected snapshot loss after VACUUM {hours} in {path}")

        query(spark, path)
        latest_samples = [measure(spark, filesystem, "query", lambda: query(spark, path))[1]
                          for _ in range(args.repeats)]
        old_times = []
        if 0 in readable:
            query(spark, path, 0)
            old_times = [measure(spark, filesystem, "query", lambda: query(spark, path, 0))[1]["query_seconds"]
                         for _ in range(args.repeats)]
        query_metrics = {key: median(sample[key] for sample in latest_samples)
                         for key in latest_samples[0]}
        yield {
            "profile": profile, "batch_rows": batch_rows, "versions": args.versions,
            "seed": 42, "query_repeats": args.repeats, "target_mib": target_mib,
            "scenario_count": args.scenario_count,
            "retention_plan": " ".join(map(str, args.retention_hours)),
            "retention_hours": hours, "latest_version": latest,
            "readable_versions": len(readable), "version_0_readable": int(0 in readable),
            "missing_versions": " ".join(map(str, missing)),
            "active_files_before_optimize": files_before,
            "active_files_after_optimize": files_after,
            "active_bytes_after_optimize": detail.sizeInBytes,
            "stored_bytes_before_optimize": before_optimize["stored_bytes"],
            "version_0_query_seconds": median(old_times) if old_times else "",
            **metrics, **writes, **optimize, **vacuum, **query_metrics,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--versions", type=int, default=10)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--profiles", nargs="+", choices=("append-heavy", "update-heavy"),
                        default=["append-heavy", "update-heavy"])
    parser.add_argument("--batch-rows", type=int, default=250)
    parser.add_argument("--extra-batch-rows", type=int, default=500,
                        help="Also test this batch size without compaction. Use 0 to skip.")
    parser.add_argument("--targets-mib", nargs="+", type=int, default=[0, 4, 16],
                        help="Use 0 for no compaction.")
    parser.add_argument("--retention-hours", nargs=2, type=int, default=[168, 0],
                        help="List policies from longest to shortest. Zero expires obsolete files immediately.")
    parser.add_argument("--smoke", action="store_true", help="Run one compacted scenario")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", args.run_id):
        parser.error("Use an ID with letters, digits, underscores or hyphens.")
    if args.versions < 1 or args.repeats < 1 or args.batch_rows < 1 or args.extra_batch_rows < 0:
        parser.error("Use positive versions, repeats and batch rows. Extra batch rows may be zero.")
    if len(set(args.profiles)) != len(args.profiles):
        parser.error("List each profile once.")
    if any(size < 0 for size in args.targets_mib) or len(set(args.targets_mib)) != len(args.targets_mib):
        parser.error("Provide distinct nonnegative compaction targets.")
    if args.retention_hours != sorted(set(args.retention_hours), reverse=True):
        parser.error("Provide distinct retention hours in descending order.")
    if any(hours != 0 and hours < 168 for hours in args.retention_hours):
        parser.error("Use 0 or at least 168 hours to stay within the lab's retention policies.")

    scenarios = [(profile, args.batch_rows, size) for profile in args.profiles for size in args.targets_mib]
    if args.extra_batch_rows and args.extra_batch_rows != args.batch_rows:
        scenarios.extend((profile, args.extra_batch_rows, 0) for profile in args.profiles)
    if args.smoke:
        scenarios = [("update-heavy", 250, 16)]
    args.scenario_count = len(scenarios)

    from pyspark.sql import SparkSession
    from pyspark.sql import functions as F

    output = Path("runs/block2") / f"block2-{args.run_id}.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", newline="", encoding="utf-8") as file:
        spark = SparkSession.builder.appName("Block 2 retention").getOrCreate()
        spark.sparkContext.setLogLevel("WARN")
        try:
            spark.conf.set("spark.sql.files.ignoreMissingFiles", "false")
            source = spark.read.parquet("/workspace/data/tpch/sf1/customer.parquet")
            spark.read.parquet("/workspace/data/tpch/sf1/orders.parquet").createOrReplaceTempView("orders")
            source_rows, max_key = source.agg(F.count("*"), F.max("c_custkey")).first()
            if any(batch > source_rows for _, batch, _ in scenarios):
                parser.error("Batch size cannot exceed the source row count.")
            writer = None
            for scenario in scenarios:
                for row in test_scenario(spark, args, source, source_rows, max_key, *scenario):
                    if writer is None:
                        writer = csv.DictWriter(file, fieldnames=list(row))
                        writer.writeheader()
                    writer.writerow(row)
                    file.flush()
        finally:
            spark.stop()
    print(f"Results: {output}", flush=True)


if __name__ == "__main__":
    main()
