from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "results" / "scenario-b-measurements.csv"
PLOT_PATH = ROOT / "results" / "scenario-b-performance.png"

CONDITIONS = (
    "baseline",
    "n6_delay_50ms",
    "n3_delay_50ms",
    "n3_loss_1pct",
    "n6_loss_1pct",
    "n6_rate_20mbps",
)
LABELS = (
    "Baseline",
    "N6 +50 ms",
    "N3 +50 ms",
    "N3 1% loss",
    "N6 1% loss",
    "N6 20 Mbit/s",
)
MEASUREMENTS = ("ping", "tcp", "udp", "http")
PLOTS = (
    ("ping", "primary_value", "Ping RTT", "Mean RTT (ms)"),
    ("tcp", "secondary_value", "TCP throughput", "Receiver throughput (Mbit/s)"),
    ("tcp", "tertiary_value", "TCP retransmissions", "Sender retransmissions"),
    ("udp", "primary_value", "UDP throughput", "Receiver throughput (Mbit/s)"),
    ("udp", "secondary_value", "UDP loss", "Packet loss (%)"),
    ("http", "primary_value", "HTTP response time", "Response time (ms)"),
)


def main() -> None:
    data = pd.read_csv(DATA_PATH)
    required = {
        "condition",
        "measurement",
        "repetition",
        "primary_value",
        "secondary_value",
    }
    missing = required.difference(data.columns)
    if missing:
        raise ValueError(f"Missing CSV columns: {', '.join(sorted(missing))}")

    for condition in CONDITIONS:
        for measurement in MEASUREMENTS:
            runs = data[
                (data["condition"] == condition)
                & (data["measurement"] == measurement)
            ]
            if len(runs) != 3 or set(runs["repetition"]) != {1, 2, 3}:
                raise ValueError(
                    f"{condition}/{measurement} must have repetitions 1, 2, and 3"
                )

    figure, axes = plt.subplots(3, 2, figsize=(14, 10))
    colors = (
        "#4c78a8",
        "#f58518",
        "#e45756",
        "#72b7b2",
        "#54a24b",
        "#b279a2",
    )

    for axis, (measurement, value_column, title, ylabel) in zip(
        axes.flat, PLOTS, strict=True
    ):
        means = []
        deviations = []
        for condition in CONDITIONS:
            values = data.loc[
                (data["condition"] == condition)
                & (data["measurement"] == measurement),
                value_column,
            ].to_numpy(dtype=float)
            means.append(float(np.mean(values)))
            deviations.append(float(np.std(values, ddof=1)))

        positions = np.arange(len(CONDITIONS))
        axis.bar(
            positions,
            means,
            yerr=deviations,
            capsize=4,
            color=colors,
        )
        axis.set_xticks(positions, LABELS)
        axis.set_ylabel(ylabel)
        axis.set_title(title)
        axis.grid(axis="y", alpha=0.25)
        axis.set_axisbelow(True)

    figure.suptitle(
        "Scenario B baseline, delay, loss, and rate-limit results (mean +/- SD)"
    )
    figure.tight_layout(rect=(0, 0, 1, 0.95))
    figure.savefig(PLOT_PATH, dpi=160, bbox_inches="tight")

    print(f"Loaded {len(data)} measurement runs from {DATA_PATH.relative_to(ROOT)}")
    print(f"Saved plot to {PLOT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
