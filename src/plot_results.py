"""Plot storage and Q22 timings from two completed comparison runs."""

import argparse
import csv
from pathlib import Path

import matplotlib.pyplot as plt


def read_checkpoints(path, preview):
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
    if [int(row["version"]) for row in rows] != list(range(51)):
        progress = f"last recorded version {rows[-1]['version']} of 50" if rows else "no versions recorded"
        raise ValueError(f"{path} is incomplete ({progress}).")
    if [int(row["version"]) for row in checkpoints] != list(range(0, 51, 10)):
        raise ValueError(f"{path} must contain measurements every 10 versions")
    return checkpoints


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("append_csv", type=Path)
    parser.add_argument("update_csv", type=Path)
    parser.add_argument("--preview", action="store_true", help="Plot the checkpoints available so far")
    args = parser.parse_args()

    workloads = []
    for path, label, color in (
        (args.append_csv, "Insert-heavy", "tab:blue"),
        (args.update_csv, "Update-heavy", "tab:orange"),
    ):
        try:
            rows = read_checkpoints(path, args.preview)
        except ValueError as error:
            parser.exit(1, f"{error} Use --preview to view available checkpoints.\n")
        if rows:
            workloads.append((rows, label, color))
    if not workloads:
        parser.exit(1, "No completed checkpoints are available yet.\n")

    storage, storage_ax = plt.subplots(figsize=(8, 4.5), layout="constrained")
    latency, latency_ax = plt.subplots(figsize=(8, 4.5), layout="constrained")
    for rows, label, color in workloads:
        versions = [int(row["version"]) for row in rows]
        storage_ax.plot(versions, [int(row["stored_bytes"]) / 1_000_000 for row in rows],
                        marker="o", label=label, color=color)
        for column, snapshot, style in (
            ("q22_current_ms", "latest", "-"),
            ("q22_version_0_ms", "version 0", "--"),
        ):
            latency_ax.plot(versions, [float(row[column]) / 1000 for row in rows],
                            linestyle=style, marker="o", label=f"{label}, {snapshot}", color=color)

    title_suffix = " (preview)" if args.preview else ""
    storage_ax.set(ylabel="Total stored data and log (MB)", title="Delta table storage" + title_suffix)
    latency_ax.set(ylabel="Median latency (s)", title="TPC-H Q22 query latency" + title_suffix)
    for axis in (storage_ax, latency_ax):
        axis.set(xlabel="Delta table version", xticks=range(0, 51, 10), ylim=(0, None))
        axis.legend()
        axis.grid(axis="y", alpha=0.25)
    file_suffix = "-preview" if args.preview else ""
    storage.savefig(f"results/workload-storage{file_suffix}.png", dpi=150)
    latency.savefig(f"results/workload-latency{file_suffix}.png", dpi=150)


if __name__ == "__main__":
    main()
