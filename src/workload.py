"""Choose and apply batches of customer changes."""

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


def make_plan(profile_name, versions, batch_rows, source_rows):
    """List the operations and check that each batch can run."""
    if batch_rows > source_rows:
        raise ValueError("--batch-rows cannot exceed the source row count")

    profile = PROFILES[profile_name]
    operations = ["initial_load"]
    rows = source_rows
    for step in range(versions):
        operation = profile[step % len(profile)]
        if operation != "insert" and rows < batch_rows:
            raise ValueError("The workload would run out of customers for a full batch")
        operations.append(operation)
        rows += ROW_CHANGE[operation] * batch_rows
    return operations


def checked_rows(table, version, operation, expected):
    """Verify the version and row count recorded by Delta."""
    commit = table.history(1).select("version", "operationMetrics").first()
    if commit.version != version:
        raise RuntimeError(f"Expected version {version}, found {commit.version}")
    affected = int(commit.operationMetrics[ROW_METRICS[operation]])
    if affected != expected:
        raise RuntimeError(f"Version {version}: expected {expected} affected rows, found {affected}")
    return affected


def insert_batch(source, path, order, batch_rows, first_key):
    templates = source.orderBy(*order).take(batch_rows)
    key_index = source.columns.index("c_custkey")
    batch = []
    for new_key, template in enumerate(templates, start=first_key + 1):
        row = list(template)
        row[key_index] = new_key
        batch.append(tuple(row))

    # Keep the small batch in one partition so it writes one data file.
    spark = source.sparkSession
    batch_rdd = spark.sparkContext.parallelize(batch, 1)
    new_rows = spark.createDataFrame(batch_rdd, source.schema)
    new_rows.write.format("delta").mode("append").save(path)


def apply_change(table, source, path, operation, version, max_key, args):
    from pyspark.sql import functions as F

    # The same seed and version always give the same order for the same keys.
    order = [
        F.xxhash64("c_custkey", F.lit(args.seed), F.lit(version)),
        F.col("c_custkey"),
    ]
    if operation == "insert":
        # Reserve a different range of new customer IDs for each version.
        first_key = max_key + (version - 1) * args.batch_rows
        insert_batch(source, path, order, args.batch_rows, first_key)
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
