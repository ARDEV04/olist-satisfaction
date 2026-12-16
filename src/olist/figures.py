"""Static charts for the README and report. Titles state the finding, not just the topic."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

BLUE, RED, GREY, ORANGE = "#2563eb", "#dc2626", "#6b7280", "#f59e0b"
plt.rcParams.update(
    {
        "figure.dpi": 150,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.titleweight": "bold",
        "axes.titlesize": 12,
        "font.size": 10,
    }
)


def _save(fig: plt.Figure, out: Path, name: str) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    path = out / name
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


def delay_vs_score(delay: pd.DataFrame, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(9, 4.6))
    labels = [b.split(". ", 1)[1].replace(" (up to 3 days early)", "") for b in delay["delay_bucket"]]
    colors = [BLUE if "late" not in lab else (ORANGE if "0-3" in lab else RED) for lab in labels]
    bars = ax.bar(labels, delay["avg_score"], color=colors)
    ax.bar_label(bars, labels=[f"{v:.2f}" for v in delay["avg_score"]], padding=3)
    ax.set_ylim(0, 5)
    ax.set_ylabel("Average review score (1-5)")
    ax.tick_params(axis="x", rotation=25)
    ax2 = ax.twinx()
    ax2.plot(labels, delay["low_review_rate"] * 100, color="black", marker="o", linewidth=1.5)
    ax2.set_ylabel("Share of 1-2 star reviews (%)")
    ax2.set_ylim(0, 100)
    ax2.spines["right"].set_visible(True)
    ax.set_title("Reviews collapse once an order is more than 3 days past its promised date")
    return _save(fig, out, "delay_vs_score.png")


def monthly_trend(monthly: pd.DataFrame, out: Path, peak_months: list[str]) -> Path:
    fig, ax = plt.subplots(figsize=(9, 4.4))
    x = np.arange(len(monthly))
    ax.plot(x, monthly["late_rate"] * 100, color=RED, marker="o")
    for i, m in enumerate(monthly["purchase_month"]):
        if m in peak_months:
            ax.axvspan(i - 0.4, i + 0.4, color=RED, alpha=0.10)
    ax.set_ylabel("Late deliveries (% of orders)", color=RED)
    ax.set_xticks(x[::2], monthly["purchase_month"].iloc[::2], rotation=45)
    ax2 = ax.twinx()
    ax2.plot(x, monthly["avg_score"], color=BLUE, marker="s")
    ax2.set_ylabel("Average review score", color=BLUE)
    ax2.set_ylim(3.5, 4.5)
    ax2.spines["right"].set_visible(True)
    ax.set_title("Lateness arrives in bursts (shaded), and satisfaction drops with it")
    return _save(fig, out, "monthly_trend.png")


def state_late_rate(states: pd.DataFrame, platform_rate: float, out: Path) -> Path:
    top = states.head(10).iloc[::-1]
    fig, ax = plt.subplots(figsize=(8, 4.6))
    ax.barh(top["customer_state"], top["late_rate"] * 100, color=RED)
    ax.axvline(platform_rate * 100, color=GREY, linestyle="--", label=f"platform average {platform_rate:.1%}")
    ax.legend(loc="lower right", frameon=False)
    ax.set_xlabel("Late deliveries (% of orders)")
    ax.set_title("Late deliveries cluster in the Northeast and Rio de Janeiro")
    return _save(fig, out, "state_late_rate.png")


def seller_late_distribution(scorecard: pd.DataFrame, out: Path, cutoff: float, median: float) -> Path:
    s = scorecard[scorecard["eligible"] == 1]
    fig, ax = plt.subplots(figsize=(8.5, 4.4))
    ax.hist(s["late_rate"] * 100, bins=40, color=BLUE)
    ax.axvline(median * 100, color=GREY, linestyle="--", label=f"median seller {median:.1%}")
    ax.axvline(cutoff * 100, color=RED, linestyle="--", label=f"worst 10% start at {cutoff:.1%}")
    ax.legend(frameon=False)
    ax.set_xlabel("Seller late-delivery rate (%)  (sellers with 30+ analysable orders)")
    ax.set_ylabel("Number of sellers")
    ax.set_title("Most sellers deliver on time; a tail runs late on 1 in 7 orders or worse")
    return _save(fig, out, "seller_late_distribution.png")


def cohort_heatmap(cohorts: pd.DataFrame, out: Path, max_month: int = 12) -> Path:
    pivot = (
        cohorts[(cohorts["months_since"] >= 1) & (cohorts["months_since"] <= max_month)].pivot(
            index="cohort_month", columns="months_since", values="retention"
        )
        * 100
    )
    fig, ax = plt.subplots(figsize=(9, 4.8))
    im = ax.imshow(pivot.values, cmap="Blues", vmin=0, vmax=1.0, aspect="auto")
    ax.set_xticks(range(pivot.shape[1]), pivot.columns)
    ax.set_yticks(range(pivot.shape[0]), pivot.index)
    for i in range(pivot.shape[0]):
        for j in range(pivot.shape[1]):
            v = pivot.values[i, j]
            if not np.isnan(v):
                ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=7, color="black")
    ax.set_xlabel("Months since first purchase")
    ax.set_ylabel("Acquisition cohort")
    fig.colorbar(im, ax=ax, label="% of cohort that purchased again")
    ax.set_title("Almost nobody comes back: under 1% of a cohort buys again in any given month")
    return _save(fig, out, "cohort_retention.png")
