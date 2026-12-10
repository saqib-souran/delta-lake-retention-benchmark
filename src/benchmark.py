"""Measure Delta Lake history on TPC-H SF1 customers without expiration."""

import argparse
import csv
import re
from pathlib import Path

from measurements import file_metrics, query_timings
from queries import QUERIES
from workload import PROFILES, ROW_CHANGE, apply_change, checked_rows


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--profile", choices=PROFILES, default="mixed")
    parser.add_argument("--versions", type=int, default=8, help="commits after version 0")
    parser.add_argument("--batch-rows", type=int, default=250)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--measure-every", type=int, default=1)
    parser.add_argument("--queries", nargs="+", choices=QUERIES, default=list(QUERIES))
    parser.add_argument("--data-dir", default="/workspace/data/tpch/sf1")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", args.run_id):
        parser.error("--run-id must use letters, digits, underscores or hyphens")
    if args.versions < 0 or args.batch_rows < 1 or args.repeats < 1:
        parser.error("use nonnegative --versions and positive --batch-rows and --repeats")
    if len(set(args.queries)) != len(args.queries):
        parser.error("select each query once")
    if args.measure_every < 1:
        parser.error("--measure-every must be positive")
    return args


def run(spark, args):
    from delta.tables import DeltaTable
    from pyspark.sql import functions as F

    path = f"s3a://lakehouse/experiments/baseline-{args.run_id}"
    table_path = spark._jvm.org.apache.hadoop.fs.Path(path)
    filesystem = table_path.getFileSystem(spark.sparkContext._jsc.hadoopConfiguration())
    results_path = Path("runs/block1") / f"baseline-{args.run_id}.csv"
    if filesystem.exists(table_path) or results_path.exists():
        raise FileExistsError(f"Run ID '{args.run_id}' already exists. Choose a fresh ID.")

    # Load the two input tables. Only the customer table changes.
    source = spark.read.parquet(f"{args.data_dir}/customer.parquet")
    orders = spark.read.parquet(f"{args.data_dir}/orders.parquet")
    orders.createOrReplaceTempView("orders")
    source_rows, max_key = source.agg(F.count("*"), F.max("c_custkey")).first()
    profile = PROFILES[args.profile]
    operations = ["initial_load"]
    for step in range(args.versions):
        operations.append(profile[step % len(profile)])
    expected_rows = source_rows
    if args.batch_rows > source_rows:
        raise ValueError("--batch-rows cannot exceed the source row count")
    for operation in operations[1:]:
        if operation != "insert" and expected_rows < args.batch_rows:
            raise ValueError("The workload would run out of customers for a full batch")
        expected_rows += ROW_CHANGE[operation] * args.batch_rows

    # Start a new Delta table at version 0.
    source.write.format("delta").mode("errorifexists").save(path)
    table = DeltaTable.forPath(spark, path)
    results_path.parent.mkdir(parents=True, exist_ok=True)
    with results_path.open("x", newline="", encoding="utf-8") as output:
        fields = [
            "run_id", "profile", "seed", "batch_rows", "repeats", "measure_every",
            "version", "operation", "rows_affected", "customer_rows",
            "stored_bytes", "data_bytes", "data_files", "log_bytes", "log_files",
            "checkpoint_bytes",
        ]
        for name in args.queries:
            fields.extend(f"{name}_{metric}" for metric in (
                "current_ms", "version_0_ms", "current_samples_ms",
                "version_0_samples_ms", "paired_ratio",
            ))
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        customer_rows = source_rows
        for version, operation in enumerate(operations):
            if version:
                apply_change(table, source, path, operation, version, max_key, args)

            expected = args.batch_rows if version else source_rows
            affected = checked_rows(table, version, operation, expected)
            customer_rows += ROW_CHANGE[operation] * affected
            row = {
                "run_id": args.run_id, "profile": args.profile, "seed": args.seed,
                "batch_rows": args.batch_rows, "repeats": args.repeats,
                "measure_every": args.measure_every, "version": version,
                "operation": operation, "rows_affected": affected,
                "customer_rows": customer_rows,
            }
            # Log every operation, but only measure storage and latency at checkpoints.
            if version % args.measure_every == 0 or version == args.versions:
                row.update(file_metrics(filesystem, table_path))
                for name in args.queries:
                    timings = query_timings(spark, path, QUERIES[name], args.repeats)
                    row.update({f"{name}_{metric}": value for metric, value in timings.items()})
            writer.writerow(row)
            output.flush()
            print(f"Version {version}: {operation}, {affected} rows affected", flush=True)
    print(f"Results: {results_path}")


def main():
    args = parse_args()
    from pyspark.sql import SparkSession

    spark = SparkSession.builder.appName("Lakehouse retention baseline").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    try:
        run(spark, args)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
