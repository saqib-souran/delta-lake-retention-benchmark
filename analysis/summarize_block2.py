"""Turn a complete Block 2 CSV into figures and a monthly cost estimate."""

import argparse
import csv
from pathlib import Path
from statistics import median

import matplotlib.pyplot as plt


USD_PER_EUR = 1.0846  # ECB reference rate, 8 December 2026.
USD_PER_GIB_MONTH = 0.023
USD_PER_1000_WRITE_LIST = 0.005
USD_PER_1000_READ_HEAD = 0.0004
MONTHLY_COMMITS = 30
MONTHLY_QUERIES = 1000
MONTHLY_MAINTENANCE = 4


def estimate_cost(row):
    per_month = {
        "writes": MONTHLY_COMMITS / int(row["versions"]),
        "query": MONTHLY_QUERIES,
        "optimize": MONTHLY_MAINTENANCE,
        "vacuum": MONTHLY_MAINTENANCE,
    }
    write_list = sum((float(row[f"{job}_put"]) + float(row[f"{job}_list"])) * count
                     for job, count in per_month.items())
    read_head = sum((float(row[f"{job}_head"]) + float(row[f"{job}_read_open"])) * count
                    for job, count in per_month.items())
    storage = int(row["stored_bytes"]) / 1024**3 * USD_PER_GIB_MONTH / USD_PER_EUR
    requests = (write_list * USD_PER_1000_WRITE_LIST + read_head * USD_PER_1000_READ_HEAD)
    requests /= 1000 * USD_PER_EUR
    return {
        "profile": row["profile"], "batch_rows": row["batch_rows"],
        "target_mib": row["target_mib"], "retention_hours": row["retention_hours"],
        "write_list_requests_per_month_est": round(write_list, 2),
        "read_head_requests_per_month_est": round(read_head, 2),
        "storage_eur_per_month": round(storage, 8),
        "requests_eur_per_month_est": round(requests, 8),
        "total_eur_per_month_est": round(storage + requests, 8),
    }


def scenario(row):
    target = int(row["target_mib"])
    compaction = f"{target} MiB" if target else "no compaction"
    profile = "Insert-heavy" if row["profile"] == "append-heavy" else "Update-heavy"
    return f"{profile}, {row['batch_rows']} rows, {compaction}"


def plot(rows, output):
    preserved, expired = rows[::2], rows[1::2]
    labels = [scenario(row) for row in preserved]
    fig, axes = plt.subplots(2, 2, figsize=(13, 8), sharey=True, layout="constrained")
    panels = [
        ("stored_bytes", "Stored data and log (MB)", 1_000_000),
        ("readable_versions", "Readable snapshots", 1),
        ("query_seconds", "Latest Q22 median (s)", 1),
        ("vacuum_seconds", "VACUUM duration (s)", 1),
    ]
    for ax, (field, title, scale) in zip(axes.flat, panels):
        ax.barh([i - 0.17 for i in range(len(labels))],
                [float(row[field]) / scale for row in preserved],
                height=0.32, label=f"{preserved[0]['retention_hours']}-hour retention", color="#3a74a7")
        ax.barh([i + 0.17 for i in range(len(labels))],
                [float(row[field]) / scale for row in expired],
                height=0.32, label=f"{expired[0]['retention_hours']}-hour retention", color="#d47a39")
        ax.set(yticks=range(len(labels)), yticklabels=labels, title=title)
        ax.grid(axis="x", alpha=0.2)
        ax.set_axisbelow(True)
    axes[0, 0].invert_yaxis()
    axes[0, 0].legend(loc="lower right")
    fig.suptitle("Block 2: Retention and compaction")
    fig.savefig(output, dpi=150)
    plt.close(fig)


def write_report(rows, cost, paths):
    results_path, chart_path, cost_path, report_path = paths
    before = rows[::2]
    after = rows[1::2]
    savings = [1 - int(new["stored_bytes"]) / int(old["stored_bytes"])
               for old, new in zip(before, after)]
    compactions = [row for row in before if int(row["target_mib"])]
    old_removed = sum(not int(row["version_0_readable"]) for row in after)
    remaining = [int(row["readable_versions"]) for row in after]
    sample_versions = rows[0]["versions"]
    longer, shorter = before[0]["retention_hours"], after[0]["retention_hours"]
    text = [
        "# Block 2 results",
        "",
        f"Each configuration used {sample_versions} commits on the same TPC-H SF1 customer source.",
        f"Each fresh table was measured after a {longer}-hour VACUUM and then after a {shorter}-hour VACUUM.",
        "",
        f"- The shorter policy reduced stored bytes by a median of **{median(savings):.1%}** "
        f"(range {min(savings):.1%} to {max(savings):.1%}).",
        f"- Version 0 became unreadable in **{old_removed} of {len(after)}** configurations. "
        f"Between **{min(remaining)} and {max(remaining)}** snapshots remained readable. "
        "A previous snapshot can still be read if its data files are also used by the latest snapshot.",
        "",
        "| Compaction configuration | Active files before | Active files after | Mean active file size after (MiB) |",
        "|---|---:|---:|---:|",
        *(
            f"| {scenario(r)} | {r['active_files_before_optimize']} | {r['active_files_after_optimize']} | "
            f"{int(r['active_bytes_after_optimize']) / int(r['active_files_after_optimize']) / 1024**2:.2f} |"
            for r in compactions
        ),
        "",
        "| Configuration | Retention (h) | Stored MB | Readable versions | Latest Q22 (s) | Version 0 Q22 (s) | OPTIMIZE (s) | VACUUM (s) | Estimated EUR/month |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row, estimate in zip(rows, cost):
        historical = row["version_0_query_seconds"]
        historical = f"{float(historical):.2f}" if historical else "Unavailable"
        text.append(
            f"| {scenario(row)} | {row['retention_hours']} | {int(row['stored_bytes']) / 1e6:.2f} | "
            f"{row['readable_versions']} | {float(row['query_seconds']):.2f} | {historical} | "
            f"{float(row['optimize_seconds']):.2f} | {float(row['vacuum_seconds']):.2f} | "
            f"{estimate['total_eur_per_month_est']:.5f} |"
        )
    text.extend([
        "",
        "## Interpretation",
        "",
        "Choose a retention window based on how far back readers need to go. "
        "Positive retention windows keep fresh data in this short experiment. "
        "When included, zero-hour VACUUM measures the space recoverable through immediate expiration.",
        "",
        "Use compaction when the active file count justifies a rewrite. Check active file count, "
        "query time, and maintenance time together. These trials used one local run per configuration, "
        "so latency differences are descriptive.",
        "",
        "The cost model uses the stored footprint at the end of each run, 30 commits, "
        "1,000 current queries and four maintenance cycles per month. "
        "Connector read opens approximate GET requests. The query times describe the local Spark setup.",
        "",
        f"[Measurements]({results_path.name}) [Summary chart]({chart_path.name}) [Cost model]({cost_path.name})",
        "",
    ])
    report_path.write_text("\n".join(text) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    with args.csv.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    if not rows:
        parser.error("The study CSV has no measurements yet.")
    hours = rows[0].get("retention_plan", "168 0").split()
    count = int(rows[0].get("scenario_count", 8))
    by_config = {(row["profile"], row["batch_rows"], row["target_mib"], row["retention_hours"]): row
                 for row in rows}
    pairs = sorted({key[:3] for key in by_config}, key=lambda pair: (pair[0], int(pair[1]), int(pair[2])))
    expected = {(*pair, hour) for pair in pairs for hour in hours}
    if len(pairs) != count or len(rows) != len(expected) or set(by_config) != expected:
        parser.error(f"Provide a complete study with {count} configurations and both retention measurements.")
    rows = [by_config[(*pair, hour)] for pair in pairs for hour in hours]

    cost = [estimate_cost(row) for row in rows]
    cost_path = args.csv.with_name(f"{args.csv.stem}-cost.csv")
    with cost_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(cost[0]))
        writer.writeheader()
        writer.writerows(cost)
    plot_path = args.csv.with_name(f"{args.csv.stem}-summary.png")
    plot(rows, plot_path)
    report_path = args.csv.with_name(f"{args.csv.stem}-report.md")
    write_report(rows, cost, (args.csv, plot_path, cost_path, report_path))

    savings = [1 - int(after["stored_bytes"]) / int(before["stored_bytes"])
               for before, after in zip(rows[::2], rows[1::2])]
    print(f"Median storage reduction after {hours[-1]}-hour VACUUM: {median(savings):.1%}")
    print(f"Cost estimates: {cost_path}")
    print(f"Summary figure: {plot_path}")
    print(f"Results report: {report_path}")


if __name__ == "__main__":
    main()
