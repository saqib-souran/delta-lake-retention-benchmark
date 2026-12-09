"""Measure Delta Lake history on TPC-H SF1 customers without expiration."""

import argparse
import csv
import re
from pathlib import Path
from statistics import median
from time import perf_counter


PROFILES = {
    "mixed": ("insert", "update", "delete"),
    "append-heavy": ("insert", "insert", "insert", "insert", "update"),
    "update-heavy": ("update", "update", "update", "update", "insert"),
}

ROW_METRICS = {
    "initial_load": "numOutputRows",
    "insert": "numOutputRows",
    "update": "numUpdatedRows",
    "delete": "numDeletedRows",
}

ROW_CHANGE = {"initial_load": 0, "insert": 1, "update": 0, "delete": -1}

QUERIES = {
    "q13": """
        SELECT order_count, COUNT(*) AS customer_count
        FROM (
            SELECT c.c_custkey, COUNT(o.o_orderkey) AS order_count
            FROM customers c LEFT JOIN orders o
              ON c.c_custkey = o.o_custkey
             AND o.o_comment NOT LIKE '%special%requests%'
            GROUP BY c.c_custkey
        ) AS customer_orders
        GROUP BY order_count
        ORDER BY customer_count DESC, order_count DESC
    """,
    "q22": """
        WITH eligible AS (
            SELECT c_custkey, SUBSTRING(c_phone, 1, 2) AS country_code, c_acctbal
            FROM customers
            WHERE SUBSTRING(c_phone, 1, 2) IN ('13','31','23','29','30','18','17')
        )
        SELECT country_code, COUNT(*) AS customer_count, SUM(c_acctbal) AS balance
        FROM eligible c
        WHERE c_acctbal > (SELECT AVG(c_acctbal) FROM eligible WHERE c_acctbal > 0)
          AND NOT EXISTS (SELECT 1 FROM orders o WHERE o.o_custkey = c.c_custkey)
        GROUP BY country_code
        ORDER BY country_code
    """,
}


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


def apply_change(table, source, path, operation, version, max_key, args):
    from pyspark.sql import functions as F

    # The same seed and version always give the same order for the same keys.
    order = [
        F.xxhash64("c_custkey", F.lit(args.seed), F.lit(version)),
        F.col("c_custkey"),
    ]
    if operation == "insert":
        # Number just the small insert batch instead of using a Spark window.
        templates = source.orderBy(*order).take(args.batch_rows)
        first_key = max_key + (version - 1) * args.batch_rows
        key_index = source.columns.index("c_custkey")
        batch = []
        for new_key, template in enumerate(templates, start=first_key + 1):
            row = list(template)
            row[key_index] = new_key
            batch.append(tuple(row))
        spark = source.sparkSession
        batch_rdd = spark.sparkContext.parallelize(batch, 1)
        new_rows = spark.createDataFrame(batch_rdd, source.schema)
        new_rows.write.format("delta").mode("append").save(path)
        return

    current = table.toDF()
    keys = current.orderBy(*order).limit(args.batch_rows).select("c_custkey").collect()
    key_values = [row.c_custkey for row in keys]
    if len(key_values) != args.batch_rows:
        raise ValueError("Too few customers for the requested batch size")
    condition = F.col("c_custkey").isin(key_values)
    if operation == "update":
        balance_type = current.schema["c_acctbal"].dataType
        new_balance = (F.col("c_acctbal") + 1).cast(balance_type)
        table.update(condition, {"c_acctbal": new_balance})
    else:
        table.delete(condition)


def query_latency(spark, path, version, query, repeats):
    # The first run warms up Spark and is left out of the median.
    timings = []
    for attempt in range(repeats + 1):
        start = perf_counter()
        reader = spark.read.format("delta")
        if version is not None:
            reader = reader.option("versionAsOf", version)
        customers = reader.load(path)
        customers.createOrReplaceTempView("customers")
        spark.sql(query).collect()
        if attempt > 0:
            timings.append((perf_counter() - start) * 1000)
    return round(median(timings), 3)


def run(spark, args):
    from delta.tables import DeltaTable
    from pyspark.sql import functions as F

    path = f"s3a://lakehouse/experiments/baseline-{args.run_id}"
    table_path = spark._jvm.org.apache.hadoop.fs.Path(path)
    filesystem = table_path.getFileSystem(spark.sparkContext._jsc.hadoopConfiguration())
    results_path = Path("results") / f"baseline-{args.run_id}.csv"
    if filesystem.exists(table_path) or results_path.exists():
        raise FileExistsError(f"Run ID '{args.run_id}' already exists. Choose a fresh ID.")

    source = spark.read.parquet(f"{args.data_dir}/customer.parquet")
    orders = spark.read.parquet(f"{args.data_dir}/orders.parquet")
    orders.createOrReplaceTempView("orders")
    source_rows, max_key = source.agg(F.count("*"), F.max("c_custkey")).first()
    profile = PROFILES[args.profile]
    operations = ["initial_load"]
    operations.extend(profile[step % len(profile)] for step in range(args.versions))
    expected_rows = source_rows
    if args.batch_rows > source_rows:
        raise ValueError("--batch-rows cannot exceed the source row count")
    for operation in operations[1:]:
        if operation != "insert" and expected_rows < args.batch_rows:
            raise ValueError("The workload would run out of customers for a full batch")
        expected_rows += ROW_CHANGE[operation] * args.batch_rows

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
            fields.extend([f"{name}_current_ms", f"{name}_version_0_ms"])
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        customer_rows = source_rows
        for version, operation in enumerate(operations):
            if version:
                apply_change(table, source, path, operation, version, max_key, args)

            # Use Delta's commit record to check how many rows really changed.
            commit = table.history(1).select("version", "operationMetrics").first()
            if commit.version != version:
                raise RuntimeError(f"Expected version {version}, found {commit.version}")
            affected = int(commit.operationMetrics[ROW_METRICS[operation]])
            expected = args.batch_rows if version else source_rows
            if affected != expected:
                raise RuntimeError(f"Version {version}: expected {expected} affected rows, found {affected}")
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
                    current = query_latency(spark, path, None, QUERIES[name], args.repeats)
                    row[f"{name}_current_ms"] = current
                    row[f"{name}_version_0_ms"] = query_latency(
                        spark, path, 0, QUERIES[name], args.repeats
                    )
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
