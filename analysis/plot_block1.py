"""Plot storage and Q22 timings from two completed comparison runs."""

import argparse
import csv
from pathlib import Path

import matplotlib.pyplot as plt


def read_checkpoints(path, preview, versions, checkpoints_expected):
    if not path.is_file():
        if preview:
            return []
        raise ValueError(f"{path} has not been created yet.")
    with path.open(newline="", encoding="utf-8") as file:
        rows = [row for row in csv.DictReader(file) if row.get("version")]
    checkpoints = [
        row for row in rows
        if all(row.get(field) for field in ("stored_bytes", "q22_current_ms", "q22_version_0_ms"))
    ]
    if preview:
        return checkpoints
    if [int(row["version"]) for row in rows] != list(range(versions + 1)):
        progress = f"last recorded version {rows[-1]['version']} of {versions}" if rows else "no versions recorded"
        raise ValueError(f"{path} is incomplete ({progress}).")
    if [int(row["version"]) for row in checkpoints] != checkpoints_expected:
        raise ValueError(f"{path} must contain Q22 measurements at {checkpoints_expected}")
    return checkpoints


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("append_csv", type=Path)
    parser.add_argument("update_csv", type=Path)
    parser.add_argument("--preview", action="store_true", help="Plot the checkpoints available so far")
    parser.add_argument("--versions", type=int, default=50)
    parser.add_argument("--measure-every", type=int, default=10)
    parser.add_argument("--output-dir", type=Path, default=Path("runs/block1"))
    args = parser.parse_args()
    if args.versions < 0 or args.measure_every < 1:
        parser.error("Use nonnegative versions and a positive measurement interval.")
    checkpoints = list(range(0, args.versions + 1, args.measure_every))
    if checkpoints[-1] != args.versions:
        checkpoints.append(args.versions)

    workloads = []
    for path, label, color in (
        (args.append_csv, "Insert-heavy", "tab:blue"),
        (args.update_csv, "Update-heavy", "tab:orange"),
    ):
        try:
            rows = read_checkpoints(path, args.preview, args.versions, checkpoints)
        except ValueError as error:
            parser.exit(1, f"{error} Use --preview to view available checkpoints.\n")
        if rows:
            workloads.append((rows, label, color))
    if not workloads:
        parser.exit(1, "No completed checkpoints are available yet.\n")

    storage, storage_ax = plt.subplots(figsize=(8, 4.5), layout="constrained")
    files, files_ax = plt.subplots(figsize=(8, 4.5), layout="constrained")
    latency, latency_ax = plt.subplots(figsize=(8, 4.5), layout="constrained")
    for rows, label, color in workloads:
        versions = [int(row["version"]) for row in rows]
        storage_ax.plot(versions, [int(row["stored_bytes"]) / 1_000_000 for row in rows],
                        marker="o", label=label, color=color)
        files_ax.plot(versions, [int(row["data_files"]) for row in rows],
                      marker="o", label=label, color=color)
        for column, snapshot, style in (
            ("q22_current_ms", "latest", "-"),
            ("q22_version_0_ms", "version 0", "--"),
        ):
            latency_ax.plot(versions, [float(row[column]) / 1000 for row in rows],
                            linestyle=style, marker="o", label=f"{label}, {snapshot}", color=color)

    title_suffix = " (preview)" if args.preview else ""
    storage_ax.set(ylabel="Total stored data and log (MB)", title="Delta table storage" + title_suffix)
    files_ax.set(ylabel="Stored Parquet files", title="Delta data file count" + title_suffix)
    latency_ax.set(ylabel="Median latency (s)", title="TPC-H Q22 query latency" + title_suffix)
    for axis in (storage_ax, files_ax, latency_ax):
        axis.set(xlabel="Delta table version", ylim=(0, None))
        if len(checkpoints) <= 11:
            axis.set_xticks(checkpoints)
        axis.legend()
        axis.grid(axis="y", alpha=0.25)
    file_suffix = "-preview" if args.preview else ""
    args.output_dir.mkdir(parents=True, exist_ok=True)
    storage.savefig(args.output_dir / f"workload-storage{file_suffix}.png", dpi=150)
    files.savefig(args.output_dir / f"workload-files{file_suffix}.png", dpi=150)
    latency.savefig(args.output_dir / f"workload-latency{file_suffix}.png", dpi=150)


if __name__ == "__main__":
    main()
