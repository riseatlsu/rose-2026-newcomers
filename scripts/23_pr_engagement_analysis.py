#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script 23: PR engagement analysis for newcomer pull requests.

Computes summary statistics and plots for:
  - Time to first response (hours)
  - Time to close (hours)
  - Number of comments per PR
  - Number of interactions per PR

Each metric is also broken down by PR outcome (merged vs. closed-unmerged).

Input:  out/newcomer_pr_engagement.csv  (script 14)
Output: out/pr_engagement_summary.txt
        figs/contributions/newcomer_pr_engagement.png / .eps
"""

__author__ = "Elijah Phifer"
__contact__ = "elijah.phifer@lsu.edu"

import os
import warnings

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

warnings.filterwarnings("ignore")

ROOT          = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGAGEMENT_CSV = os.path.join(ROOT, "out", "newcomer_pr_engagement.csv")
OUTPUT_TXT    = os.path.join(ROOT, "out", "pr_engagement_summary.txt")
FIGS_DIR      = os.path.join(ROOT, "figs", "contributions")
os.makedirs(FIGS_DIR, exist_ok=True)

C_MERGED = "#1F618D"
C_CLOSED = "#E74C3C"
C_ALL    = "#2C3E50"

METRICS = [
    ("time_to_first_response_hours", "Time to First Response (hours)"),
    ("time_to_close_hours",          "Time to Close (hours)"),
    ("n_comments",                   "Comments per PR"),
    ("n_interactions",               "Interactions per PR"),
]


def iqr(s):
    return s.quantile(0.75) - s.quantile(0.25)


def sig_stars(p):
    if p < 0.001: return "***"
    if p < 0.01:  return "**"
    if p < 0.05:  return "*"
    return "n.s."


def summarise(series, label):
    s = series.dropna()
    return {
        "label":  label,
        "n":      len(s),
        "median": round(s.median(), 1),
        "mean":   round(s.mean(), 2),
        "iqr":    round(iqr(s), 1),
        "min":    round(s.min(), 1),
        "max":    round(s.max(), 1),
    }


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    print("Loading PR engagement data...")
    df = pd.read_csv(ENGAGEMENT_CSV)
    print(f"  {len(df):,} newcomer PRs")

    merged  = df[df["pr_merged"] == True]
    closed  = df[df["pr_merged"] == False]
    print(f"  Merged: {len(merged):,}  |  Closed-unmerged: {len(closed):,}")

    lines = [
        "PR Engagement Summary — Newcomer Pull Requests",
        "=" * 72,
        "",
    ]

    for col, label in METRICS:
        all_s    = df[col].dropna()
        merge_s  = merged[col].dropna()
        closed_s = closed[col].dropna()

        # Mann-Whitney between merged and closed groups
        if len(merge_s) >= 5 and len(closed_s) >= 5:
            U, p = stats.mannwhitneyu(merge_s, closed_s, alternative="two-sided")
            sig = sig_stars(p)
        else:
            U, p, sig = None, None, "—"

        lines += [
            f"{label}",
            "-" * 60,
            f"  All     n={len(all_s):4d}  median={all_s.median():8.1f}  "
            f"mean={all_s.mean():8.2f}  IQR={iqr(all_s):.1f}",
            f"  Merged  n={len(merge_s):4d}  median={merge_s.median():8.1f}  "
            f"mean={merge_s.mean():8.2f}  IQR={iqr(merge_s):.1f}",
            f"  Closed  n={len(closed_s):4d}  median={closed_s.median():8.1f}  "
            f"mean={closed_s.mean():8.2f}  IQR={iqr(closed_s):.1f}",
        ]
        if U is not None:
            lines.append(f"  Mann-Whitney U={U:.0f}  p={p:.4f}  {sig}")
        lines.append("")

        print(f"\n[{label}]")
        print(f"  All     median={all_s.median():.1f}  mean={all_s.mean():.2f}")
        print(f"  Merged  median={merge_s.median():.1f}  mean={merge_s.mean():.2f}")
        print(f"  Closed  median={closed_s.median():.1f}  mean={closed_s.mean():.2f}")
        if U is not None:
            print(f"  U={U:.0f}  p={p:.4f}  {sig}")

    with open(OUTPUT_TXT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"\nSaved: {OUTPUT_TXT}")

    _plot(df, merged, closed)


def _plot(df, merged, closed):
    """
    2×2 grid: one panel per metric.
    Each panel: side-by-side box plots (All / Merged / Closed-unmerged),
    clipped at 99th percentile for readability.
    """
    fig, axes = plt.subplots(2, 2, figsize=(12, 8))
    axes = axes.flatten()

    for ax, (col, label) in zip(axes, METRICS):
        p99 = df[col].quantile(0.99)

        all_s    = df[col].dropna().clip(upper=p99)
        merge_s  = merged[col].dropna().clip(upper=p99)
        closed_s = closed[col].dropna().clip(upper=p99)

        data   = [all_s, merge_s, closed_s]
        labels = [
            f"All\n(n={len(all_s)})",
            f"Merged\n(n={len(merge_s)})",
            f"Closed\n(n={len(closed_s)})",
        ]
        colors = [C_ALL, C_MERGED, C_CLOSED]

        bp = ax.boxplot(
            data, labels=labels, patch_artist=True, showfliers=False,
            medianprops=dict(color="black", linewidth=2),
            whiskerprops=dict(linewidth=1.4),
            capprops=dict(linewidth=1.4),
        )
        for patch, color in zip(bp["boxes"], colors):
            patch.set_facecolor(color)
            patch.set_alpha(0.70)

        # Annotate medians
        for i, s in enumerate([df[col].dropna(), merged[col].dropna(), closed[col].dropna()], start=1):
            med = s.median()
            if not np.isnan(med):
                ax.text(i, s.clip(upper=p99).median() + p99 * 0.02,
                        f"md={med:.1f}", ha="center", va="bottom",
                        fontsize=8, fontweight="bold")

        ax.set_title(label, fontsize=10, fontweight="bold")
        ax.set_ylabel(label, fontsize=9)
        ax.grid(axis="y", alpha=0.25)
        ax.tick_params(labelsize=9)

    fig.suptitle("PR Engagement Metrics — Newcomer Pull Requests",
                 fontsize=12, fontweight="bold")
    fig.tight_layout()

    for ext in ("png", "eps"):
        p = os.path.join(FIGS_DIR, f"newcomer_pr_engagement.{ext}")
        fig.savefig(p, dpi=300, bbox_inches="tight")
        print(f"  Saved {p}")
    plt.close(fig)


if __name__ == "__main__":
    main()
