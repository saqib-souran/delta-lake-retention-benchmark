"""Compare latency across three independent runs of each workload."""

import argparse
import csv
from pathlib import Path
from statistics import median

import matplotlib.pyplot as plt


VERSIONS = list(range(0, 51, 10))


def read_run(path, profile):
    with path.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    if [int(row["version"]) for row in rows] != list(range(51)):
        raise ValueError(f"{path} must contain versions 0 through 50")
    if any((row["profile"], row["seed"], row["batch_rows"], row["repeats"])
           != (profile, "42", "250", "5") for row in rows):
        raise ValueError(f"{path} does not match the repeated experiment settings")
    measured = [row for row in rows if row.get("q22_paired_ratio")]
    if [int(row["version"]) for row in measured] != VERSIONS:
        raise ValueError(f"{path} is missing paired timings at one or more checkpoints")
    return measured


def draw_runs(ax, runs, column, color, label, scale=1):
    values = [[float(row[column]) / scale for row in run] for run in runs]
    grouped = list(zip(*values))
    ax.fill_between(VERSIONS, [min(group) for group in grouped],
                    [max(group) for group in grouped], color=color, alpha=0.16)
    ax.plot(VERSIONS, [median(group) for group in grouped], marker="o",
            color=color, label=label)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--append", type=Path, nargs=3, required=True)
    parser.add_argument("--update", type=Path, nargs=3, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("runs/block1"))
    args = parser.parse_args()
    paths = args.append + args.update
    if len({path.resolve() for path in paths}) != 6:
        parser.error("Provide six distinct CSV files")

    fig, axes = plt.subplots(1, 3, figsize=(13, 4), layout="constrained")
    for paths, profile, label, color in (
        (args.append, "append-heavy", "Insert-heavy", "tab:blue"),
        (args.update, "update-heavy", "Update-heavy", "tab:orange"),
    ):
        try:
            runs = [read_run(path, profile) for path in paths]
        except (OSError, ValueError, KeyError) as error:
            parser.error(str(error))
        draw_runs(axes[0], runs, "q22_current_ms", color, label, scale=1000)
        draw_runs(axes[1], runs, "q22_version_0_ms", color, label, scale=1000)
        draw_runs(axes[2], runs, "q22_paired_ratio", color, label)

    axes[0].set(title="Latest version", ylabel="Median latency (s)")
    axes[1].set(title="Version 0 reference", ylabel="Median latency (s)")
    axes[2].set(title="Latest relative to version 0", ylabel="Paired latency ratio")
    axes[2].axhline(1, color="gray", linestyle="--", linewidth=1)
    for ax in axes:
        ax.set(xlabel="Delta table version", xticks=VERSIONS, ylim=(0, None))
        ax.grid(axis="y", alpha=0.25)
    axes[0].legend()
    fig.suptitle("TPC-H Q22 across three runs per workload (line: median, band: min to max)")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output_dir / "workload-latency-repeated.png", dpi=150)


if __name__ == "__main__":
    main()
