#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script 20: Newcomer contribution detail plots.

Generates plots 4, 5, and 6 from the newcomer analysis:

  Plot 4 — Bar chart: top file extensions touched in a newcomer's first
            contribution (with optional split by merged/closed outcome).

  Plot 5 — Box/violin plots: distributions of additions and deletions
            for newcomers' first contribution.

  Plot 6 — Split by PR outcome (merged vs. closed-unmerged):
    6A: side-by-side box plots of additions & deletions by outcome
    6B: side-by-side bar chart of file extensions by outcome

Input:  out/newcomer_first_contributions.csv  (script 12)
        out/newcomer_pr_outcomes.csv           (script 13)
Output: figs/ (PNG + EPS)
"""

__author__ = "Elijah Phifer"
__contact__ = "elijah.phifer@lsu.edu"

import os
import warnings
from collections import Counter

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIRST_CONTRIBS_CSV = os.path.join(ROOT, "out", "newcomer_first_contributions.csv")
PR_OUTCOMES_CSV = os.path.join(ROOT, "out", "newcomer_pr_outcomes.csv")
NEWCOMER_SUCCESS_CSV = os.path.join(ROOT, "out", "newcomer_success.csv")
FIGS_DIR = os.path.join(ROOT, "figs", "contributions")
os.makedirs(FIGS_DIR, exist_ok=True)

# Palette
C_MERGED = "#1F618D"   # blue
C_CLOSED = "#E74C3C"   # red
C_ALL = "#2C3E50"      # dark slate

# Extensions to exclude from "interesting" analysis (too generic / noise)
SKIP_EXTS = {"none", "", "nan"}

# Top N extensions to show
TOP_EXTS = 20


def _save(fig, name):
    for ext in ("png", "eps"):
        p = os.path.join(FIGS_DIR, f"{name}.{ext}")
        fig.savefig(p, dpi=300, bbox_inches="tight")
        print(f"  Saved {p}")
    plt.close(fig)


def parse_ext_list(val):
    """Parse pipe-separated file_extensions string into list."""
    if pd.isna(val) or str(val).strip().lower() in SKIP_EXTS:
        return []
    return [e.strip().lower() for e in str(val).split("|")
            if e.strip() and e.strip().lower() not in SKIP_EXTS]


# ---------------------------------------------------------------------------
# Plot 4: top file extensions (all newcomers)
# ---------------------------------------------------------------------------

def plot_top_extensions(df, top_n=TOP_EXTS, filename="newcomer_file_extensions"):
    """Bar chart of most-common file extensions in newcomers' first contribution."""
    all_exts = []
    for val in df["file_extensions"]:
        all_exts.extend(parse_ext_list(val))

    counter = Counter(all_exts)
    top = counter.most_common(top_n)
    if not top:
        print("  [Plot 4] No extension data found — skipping.")
        return

    labels, counts = zip(*top)
    x = range(len(labels))

    fig, ax = plt.subplots(figsize=(8, 4))
    bars = ax.bar(x, counts, color=C_ALL, edgecolor="white", width=0.7)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=45, ha="right", fontsize=9)
    ax.set_ylabel("Number of First Contributions", fontsize=10)
    ax.set_title("Top File Extensions Touched by Newcomers\n(first contribution to repo)", fontsize=11, fontweight="bold")
    ax.yaxis.set_major_locator(ticker.MaxNLocator(integer=True))
    ax.grid(axis="y", alpha=0.3)

    # Value labels
    for bar in bars:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2, h + 0.5,
                f"{int(h)}", ha="center", va="bottom", fontsize=7)

    fig.tight_layout()
    _save(fig, filename)


# ---------------------------------------------------------------------------
# Plot 5: distribution of additions & deletions
# ---------------------------------------------------------------------------

def plot_contribution_size(df, filename="newcomer_contribution_size"):
    """Standard box-and-whisker plot of additions and deletions side by side."""
    add_vals = df["additions"].clip(upper=df["additions"].quantile(0.99)).dropna()
    del_vals = df["deletions"].clip(upper=df["deletions"].quantile(0.99)).dropna()

    fig, ax = plt.subplots(figsize=(6, 4))

    data = [add_vals, del_vals]
    labels = ["Additions", "Deletions"]
    colors = ["#2ECC71", "#E74C3C"]

    bp = ax.boxplot(data, labels=labels, patch_artist=True, showfliers=False,
                    medianprops=dict(color="black", linewidth=2),
                    whiskerprops=dict(linewidth=1.5),
                    capprops=dict(linewidth=1.5))
    for patch, color in zip(bp["boxes"], colors):
        patch.set_facecolor(color)
        patch.set_alpha(0.7)

    ax.set_ylabel("Lines Changed (99th pct. clipped)", fontsize=10)
    ax.set_title("Size of Newcomers' First Contribution", fontsize=11, fontweight="bold")
    ax.grid(axis="y", alpha=0.3)
    ax.tick_params(labelsize=10)

    fig.tight_layout()
    _save(fig, filename)


# ---------------------------------------------------------------------------
# Plot 6A: additions & deletions split by PR outcome
# ---------------------------------------------------------------------------

def plot_outcome_size(pr_df, filename="newcomer_pr_outcome_size"):
    """Side-by-side box plots of additions / deletions split by merged vs. closed."""
    merged = pr_df[pr_df["pr_merged"] == True]
    closed = pr_df[pr_df["pr_merged"] == False]

    if len(merged) == 0 or len(closed) == 0:
        print("  [Plot 6A] Insufficient PR outcome data — skipping.")
        return

    fig, axes = plt.subplots(1, 2, figsize=(7, 4), sharey=True)

    for ax, col, title in [
        (axes[0], "additions", "Additions"),
        (axes[1], "deletions", "Deletions"),
    ]:
        p99 = pr_df[col].quantile(0.99)
        m_vals = merged[col].clip(upper=p99).dropna()
        c_vals = closed[col].clip(upper=p99).dropna()

        data = [m_vals, c_vals]
        labels = [f"Merged\n(n={len(m_vals)})", f"Closed\n(n={len(c_vals)})"]
        colors = [C_MERGED, C_CLOSED]

        bp = ax.boxplot(data, labels=labels, patch_artist=True, showfliers=False,
                        medianprops=dict(color="black", linewidth=2),
                        whiskerprops=dict(linewidth=1.5),
                        capprops=dict(linewidth=1.5))
        for patch, color in zip(bp["boxes"], colors):
            patch.set_facecolor(color)
            patch.set_alpha(0.6)

        ax.set_title(f"First PR {title}\nby Outcome", fontsize=9, fontweight="bold")
        ax.set_ylabel("Lines Changed (99th pct. clipped)", fontsize=9)
        ax.grid(axis="y", alpha=0.3)
        ax.tick_params(labelsize=9)

    fig.suptitle("Newcomer First PR Size by Outcome (Merged vs. Closed)", fontsize=11, fontweight="bold")
    fig.tight_layout()
    _save(fig, filename)


# ---------------------------------------------------------------------------
# Plot 6B: file extensions split by PR outcome
# ---------------------------------------------------------------------------

def plot_outcome_extensions(pr_df, top_n=15, filename="newcomer_pr_outcome_extensions"):
    """Grouped bar chart of file extensions split by merged vs. closed."""
    merged = pr_df[pr_df["pr_merged"] == True]
    closed = pr_df[pr_df["pr_merged"] == False]

    def count_exts(sub):
        c = Counter()
        for val in sub["file_extensions"]:
            c.update(parse_ext_list(val))
        return c

    merged_counts = count_exts(merged)
    closed_counts = count_exts(closed)

    # Union of top extensions across both groups
    combined = Counter()
    combined.update(merged_counts)
    combined.update(closed_counts)
    top_exts = [ext for ext, _ in combined.most_common(top_n)]

    if not top_exts:
        print("  [Plot 6B] No extension data for PR outcomes — skipping.")
        return

    x = np.arange(len(top_exts))
    width = 0.38

    m_vals = [merged_counts.get(e, 0) for e in top_exts]
    c_vals = [closed_counts.get(e, 0) for e in top_exts]

    fig, ax = plt.subplots(figsize=(9, 4.5))
    bars_m = ax.bar(x - width / 2, m_vals, width, label="Merged", color=C_MERGED, alpha=0.8, edgecolor="white")
    bars_c = ax.bar(x + width / 2, c_vals, width, label="Closed (unmerged)", color=C_CLOSED, alpha=0.8, edgecolor="white")

    ax.set_xticks(x)
    ax.set_xticklabels(top_exts, rotation=45, ha="right", fontsize=9)
    ax.set_ylabel("Number of First PRs", fontsize=10)
    ax.set_title("File Extensions in Newcomer First PRs by Outcome", fontsize=11, fontweight="bold")
    ax.legend(fontsize=9, framealpha=0.5)
    ax.yaxis.set_major_locator(ticker.MaxNLocator(integer=True))
    ax.grid(axis="y", alpha=0.3)
    ax.tick_params(labelsize=9)

    fig.tight_layout()
    _save(fig, filename)


# ---------------------------------------------------------------------------
# Plot 7: Newcomer success — eventually merged vs never merged vs no PRs
# ---------------------------------------------------------------------------

STARS_ORDER = ["0-9", "10-49", "50-199", "200+"]
AGE_ORDER = ["<2 yr", "2-5 yr", "5-10 yr", "10+ yr"]

C_EVENTUALLY = "#1F618D"   # blue  — eventually merged
C_NEVER      = "#E74C3C"   # red   — had PRs, none merged
C_NO_PRS     = "#95A5A6"   # grey  — no PRs found


def plot_newcomer_success(success_df, filename="newcomer_success"):
    """
    Two panels:
      Left  — Overall stacked bar (single bar, three segments)
      Right — Stacked bars broken down by stars bucket
    """
    OUTCOME_LABELS = {
        "eventually_merged": "Eventually Merged",
        "never_merged":      "Never Merged",
        "no_prs":            "No PRs Found",
    }
    OUTCOME_COLORS = {
        "eventually_merged": C_EVENTUALLY,
        "never_merged":      C_NEVER,
        "no_prs":            C_NO_PRS,
    }
    OUTCOME_ORDER = ["eventually_merged", "never_merged", "no_prs"]

    fig, axes = plt.subplots(1, 2, figsize=(10, 5),
                             gridspec_kw={"width_ratios": [1, 3]})

    # --- Left: overall ---
    ax = axes[0]
    total = len(success_df)
    counts = success_df["outcome"].value_counts()
    bottom = 0
    for outcome in OUTCOME_ORDER:
        n = counts.get(outcome, 0)
        pct = 100 * n / total
        ax.bar(0, n, bottom=bottom, color=OUTCOME_COLORS[outcome],
               label=f"{OUTCOME_LABELS[outcome]} ({pct:.1f}%)", width=0.5, edgecolor="white")
        if pct >= 3:
            ax.text(0, bottom + n / 2, f"{pct:.1f}%",
                    ha="center", va="center", fontsize=9, color="white", fontweight="bold")
        bottom += n

    ax.set_xticks([0])
    ax.set_xticklabels(["All\nNewcomers"], fontsize=10)
    ax.set_ylabel("Number of Newcomers", fontsize=10)
    ax.set_title("Overall", fontsize=10, fontweight="bold")
    ax.grid(axis="y", alpha=0.3)
    ax.tick_params(labelsize=9)

    # --- Right: by stars bucket ---
    ax = axes[1]
    buckets = [b for b in STARS_ORDER if b in success_df["stars_bucket"].values]
    x = np.arange(len(buckets))

    for i, outcome in enumerate(OUTCOME_ORDER):
        sub = success_df[success_df["outcome"] == outcome]
        bucket_counts = sub["stars_bucket"].value_counts()
        heights = [bucket_counts.get(b, 0) for b in buckets]
        bottoms = [
            success_df[success_df["stars_bucket"] == b]["outcome"]
            .isin(OUTCOME_ORDER[:i]).sum()
            for b in buckets
        ]
        ax.bar(x, heights, bottom=bottoms, color=OUTCOME_COLORS[outcome],
               label=OUTCOME_LABELS[outcome], edgecolor="white")

    ax.set_xticks(x)
    ax.set_xticklabels([f"{b} stars" for b in buckets], fontsize=9)
    ax.set_ylabel("Number of Newcomers", fontsize=10)
    ax.set_title("By Repository Stars", fontsize=10, fontweight="bold")
    ax.grid(axis="y", alpha=0.3)
    ax.tick_params(labelsize=9)

    # Shared legend below both panels
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=3, fontsize=9,
               framealpha=0.5, bbox_to_anchor=(0.5, -0.08))

    fig.suptitle("Newcomer Success: Did They Ever Get a PR Merged?",
                 fontsize=12, fontweight="bold")
    fig.tight_layout()
    _save(fig, filename)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    print("Loading newcomer first contributions...")
    if not os.path.exists(FIRST_CONTRIBS_CSV):
        print(f"  ERROR: {FIRST_CONTRIBS_CSV} not found. Run script 15 first.")
        return
    df = pd.read_csv(FIRST_CONTRIBS_CSV, dtype={"file_extensions": str, "commit_type": str},
                     low_memory=False)
    df["additions"] = pd.to_numeric(df["additions"], errors="coerce").fillna(0)
    df["deletions"] = pd.to_numeric(df["deletions"], errors="coerce").fillna(0)
    print(f"  {len(df):,} newcomer first contributions loaded")

    print("\n[Plot 4] Top file extensions...")
    plot_top_extensions(df)

    print("\n[Plot 5] Contribution size distributions...")
    plot_contribution_size(df)

    print("\nLoading PR outcome data...")
    if not os.path.exists(PR_OUTCOMES_CSV):
        print(f"  ERROR: {PR_OUTCOMES_CSV} not found. Run script 16 first.")
    else:
        pr_df = pd.read_csv(PR_OUTCOMES_CSV, dtype={"file_extensions": str},
                            low_memory=False)
        pr_df["additions"] = pd.to_numeric(pr_df["additions"], errors="coerce").fillna(0)
        pr_df["deletions"] = pd.to_numeric(pr_df["deletions"], errors="coerce").fillna(0)
        print(f"  {len(pr_df):,} newcomer PR records loaded")
        print(f"  Merged: {pr_df['pr_merged'].sum()}, Closed: {(~pr_df['pr_merged']).sum()}")

        print("\n[Plot 6A] PR outcome size distributions...")
        plot_outcome_size(pr_df)

        print("\n[Plot 6B] PR outcome file extensions...")
        plot_outcome_extensions(pr_df)

    print("\nLoading newcomer success data...")
    if not os.path.exists(NEWCOMER_SUCCESS_CSV):
        print(f"  ERROR: {NEWCOMER_SUCCESS_CSV} not found. Run script 19 first.")
    else:
        success_df = pd.read_csv(NEWCOMER_SUCCESS_CSV, dtype={"outcome": str, "stars_bucket": str},
                                 low_memory=False)
        print(f"  {len(success_df):,} newcomer records loaded")
        print("\n[Plot 7] Newcomer success...")
        plot_newcomer_success(success_df)

    print("\nDone. All plots saved to figs/")


if __name__ == "__main__":
    main()
