"""Figures for the README (static PNGs)."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import roc_curve

SURFACE, TEXT, TEXT2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
SEQ = ["#fcfcfb", "#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]

plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "axes.edgecolor": GRID, "axes.labelcolor": TEXT2, "axes.titlecolor": TEXT,
    "axes.titlesize": 11, "axes.titleweight": "bold", "axes.labelsize": 9,
    "xtick.color": TEXT2, "ytick.color": TEXT2, "xtick.labelsize": 8, "ytick.labelsize": 8,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "axes.spines.top": False, "axes.spines.right": False,
    "legend.frameon": False, "legend.fontsize": 8, "font.size": 9,
    "lines.linewidth": 1.8, "figure.dpi": 150,
})


def _save(fig, path):
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def monthly_overview(kpis: pd.DataFrame, path):
    k = kpis.copy()
    k["date"] = pd.to_datetime(k["month"] + "-01")
    partial = k["month"] == k["month"].max()
    fig, axes = plt.subplots(1, 3, figsize=(13, 3.6))
    panels = [("net_revenue", "Net revenue per month (GBP thousands)", 1e-3),
              ("active_customers", "Active customers per month", 1),
              ("avg_order_value", "Average order value (GBP)", 1)]
    for ax, (col, title, scale) in zip(axes, panels):
        ax.bar(k.date[~partial], k[col][~partial] * scale, width=20, color=SERIES[0])
        ax.bar(k.date[partial], k[col][partial] * scale, width=20, color="#9ec5f4")
        ax.set_title(title, loc="left", fontsize=10)
        ax.tick_params(axis="x", rotation=30)
    axes[0].text(k.date.iloc[-1], k.net_revenue.iloc[-1] * 1e-3, " Dec 2011\n (9 days)", fontsize=7, color=TEXT2,
                 va="bottom")
    fig.tight_layout()
    _save(fig, path)


def cohort_heatmap(cohorts: pd.DataFrame, path, max_months: int = 12):
    table = cohorts.pivot(index="cohort", columns="months_since_first", values="retention")
    table = table.loc[:, 1:max_months]
    sizes = cohorts[cohorts.months_since_first == 0].set_index("cohort")["customers"]
    fig, ax = plt.subplots(figsize=(10, 8))
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list("seq", SEQ)
    data = table.to_numpy() * 100
    ax.imshow(np.ma.masked_invalid(data), cmap=cmap, vmin=0, vmax=50, aspect="auto")
    ax.grid(False)
    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            if not np.isnan(data[i, j]):
                ax.text(j, i, f"{data[i, j]:.0f}", ha="center", va="center", fontsize=7,
                        color="white" if data[i, j] > 30 else TEXT)
    ax.set_xticks(range(table.shape[1]), table.columns)
    ax.set_yticks(range(table.shape[0]), [f"{c}  (n={sizes.get(c, 0)})" for c in table.index])
    ax.set_xlabel("months after first purchase")
    ax.set_title("Repeat-purchase rate by monthly cohort (% of the cohort buying in that month)", loc="left", fontsize=10)
    fig.tight_layout()
    _save(fig, path)


def segments(summary: pd.DataFrame, path):
    fig, ax = plt.subplots(figsize=(8, 3.8))
    y = np.arange(len(summary))
    h = 0.38
    ax.barh(y - h / 2, summary.share_of_customers_pct, height=h * 0.95, color="#9ec5f4", label="share of customers")
    ax.barh(y + h / 2, summary.share_of_revenue_pct, height=h * 0.95, color=SERIES[0], label="share of revenue")
    for yi, (c, r) in enumerate(zip(summary.share_of_customers_pct, summary.share_of_revenue_pct)):
        ax.text(c + 0.6, yi - h / 2, f"{c:.0f}%", va="center", fontsize=7.5, color=TEXT2)
        ax.text(r + 0.6, yi + h / 2, f"{r:.0f}%", va="center", fontsize=7.5, color=TEXT)
    ax.set_yticks(y, summary.index)
    ax.invert_yaxis()
    ax.set_xlabel("%")
    ax.legend(loc="lower right")
    ax.set_title("RFM segments: who the customers are and where the money comes from", loc="left", fontsize=10)
    fig.tight_layout()
    _save(fig, path)


def concentration(conc: pd.DataFrame, path):
    fig, ax = plt.subplots(figsize=(5.6, 4.4))
    x = np.concatenate([[0], conc.share_of_customers.to_numpy()]) * 100
    yv = np.concatenate([[0], conc.share_of_revenue.to_numpy()]) * 100
    ax.plot(x, yv, color=SERIES[0])
    ax.plot([0, 100], [0, 100], color=TEXT2, ls="--", lw=1)
    for share in (1, 10, 20):
        v = np.interp(share, x, yv)
        ax.plot([share], [v], "o", color=SERIES[1], ms=6)
        ax.annotate(f"top {share}% of customers\n= {v:.0f}% of revenue", (share, v), xytext=(12, -22 if share > 1 else -4),
                    textcoords="offset points", fontsize=7.5, color=TEXT)
    ax.set_xlabel("customers, ranked by net revenue (%)")
    ax.set_ylabel("cumulative share of net revenue (%)")
    ax.set_title("Revenue concentration", loc="left")
    fig.tight_layout()
    _save(fig, path)


def churn_charts(y_true, scores: dict, path):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4))
    y_true = np.asarray(y_true)
    for i, (name, s) in enumerate(scores.items()):
        fpr, tpr, _ = roc_curve(y_true, s)
        axes[0].plot(fpr, tpr, color=SERIES[i], label=name)
        order = np.argsort(-np.asarray(s), kind="stable")
        captured = np.concatenate([[0], np.cumsum(y_true[order])]) / y_true.sum()
        contacted = np.arange(len(y_true) + 1) / len(y_true)
        axes[1].plot(100 * contacted, 100 * captured, color=SERIES[i], label=name)
    axes[0].plot([0, 1], [0, 1], color=TEXT2, ls="--", lw=1)
    axes[0].set_xlabel("false positive rate")
    axes[0].set_ylabel("true positive rate")
    axes[0].set_title("ROC, test snapshot (1 Sep 2011)", loc="left")
    axes[0].legend(loc="lower right")
    axes[1].plot([0, 100], [0, 100], color=TEXT2, ls="--", lw=1)
    axes[1].axvline(20, color=GRID, lw=1)
    axes[1].set_xlabel("customers contacted, highest churn risk first (%)")
    axes[1].set_ylabel("churners reached (%)")
    axes[1].set_title("Cumulative gains for a retention campaign", loc="left")
    fig.tight_layout()
    _save(fig, path)
