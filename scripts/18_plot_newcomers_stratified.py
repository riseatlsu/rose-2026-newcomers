#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script 18: Newcomers over time, stratified.

Generates three sets of small-multiples line charts using the 30-week
inflow data joined with per-repo metadata:

  Plot 1 — Stratified by stars bucket (0-9, 10-49, 50-199, 200+)
  Plot 2 — Stratified by project age bucket (<2yr, 2-5yr, 5-10yr, 10+yr)
  Plot 3 — Top-N organisations/owners by newcomer count (ranked bar + time series)

Input:  scripts/tables/inflow.csv
        out/filtered_repo_dataset.csv
Output: figs/ (PNG + EPS)
"""

__author__ = "Elijah Phifer"
__contact__ = "elijah.phifer@lsu.edu"

import os
import warnings
from datetime import date, timedelta

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

# Reference window — must match 15_inflow.py and 12_newcomer_first_contributions.py
_WINDOW_START = date(2025, 5, 3)
_WINDOW_END   = date(2026, 4, 25)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INFLOW_CSV = os.path.join(ROOT, "scripts", "tables", "inflow.csv")
FILTERED_CSV = os.path.join(ROOT, "out", "filtered_repo_dataset.csv")
FIGS_DIR = os.path.join(ROOT, "figs", "stratified")
os.makedirs(FIGS_DIR, exist_ok=True)

# --- colour palette (colour-blind-friendly) ---
PALETTE = ["#1F618D", "#A9B83E", "#9B59B6", "#E74C3C", "#BC6C25",
           "#2ECC71", "#E67E22", "#3498DB", "#95A5A6", "#F39C12",
           "#1ABC9C", "#D35400"]

WEEK_ORDER = [
    "(18, 2025)", "(19, 2025)", "(20, 2025)", "(21, 2025)", "(22, 2025)",
    "(23, 2025)", "(24, 2025)", "(25, 2025)", "(26, 2025)", "(27, 2025)",
    "(28, 2025)", "(29, 2025)", "(30, 2025)", "(31, 2025)", "(32, 2025)",
    "(33, 2025)", "(34, 2025)", "(35, 2025)", "(36, 2025)", "(37, 2025)",
    "(38, 2025)", "(39, 2025)", "(40, 2025)", "(41, 2025)", "(42, 2025)",
    "(43, 2025)", "(44, 2025)", "(45, 2025)", "(46, 2025)", "(47, 2025)",
    "(48, 2025)", "(49, 2025)", "(50, 2025)", "(51, 2025)", "(52, 2025)",
    "(1, 2025)",  # ISO week 1 (Dec 29-31 2025, calendar year still 2025)
    "(1, 2026)", "(2, 2026)", "(3, 2026)", "(4, 2026)", "(5, 2026)",
    "(6, 2026)", "(7, 2026)", "(8, 2026)", "(9, 2026)", "(10, 2026)",
    "(11, 2026)", "(12, 2026)", "(13, 2026)", "(14, 2026)", "(15, 2026)",
    "(16, 2026)", "(17, 2026)",
]

def _weeks_to_months(inflow_df, week_cols):
    """
    Aggregate weekly columns into monthly columns.
    Scans actual dates from the window start to handle the ISO-week/calendar-year
    quirk (Dec 29-31 carry ISO week 1 but calendar year Y).
    Returns (df_with_month_cols, ordered_list_of_month_labels).
    """
    col_set = set(week_cols)
    week_to_month = {}
    d = _WINDOW_START
    while d <= _WINDOW_END:
        wt = f"({d.isocalendar()[1]}, {d.year})"
        if wt in col_set and wt not in week_to_month:
            week_to_month[wt] = d.strftime("%b %Y")
        d += timedelta(days=1)

    month_groups = {}
    month_order = []
    for col in week_cols:
        label = week_to_month.get(col)
        if not label:
            continue
        if label not in month_groups:
            month_groups[label] = []
            month_order.append(label)
        month_groups[label].append(col)

    for label in month_order:
        inflow_df[label] = inflow_df[month_groups[label]].sum(axis=1)

    return inflow_df, month_order


def load_inflow(inflow_path, filtered_path):
    """Return long-form inflow DataFrame (monthly) joined with repo metadata."""
    inflow = pd.read_csv(inflow_path)
    meta = pd.read_csv(
        filtered_path,
        usecols=["full_name", "Number of stars", "Repository age (months)", "Owner",
                 "owner_type", "has_contributing", "has_newcomer_labels"],
    )
    meta.rename(columns={
        "Number of stars": "stars",
        "Repository age (months)": "age_months",
        "Owner": "org",
    }, inplace=True)

    # Select only the week columns that belong to our study window
    week_cols = [c for c in inflow.columns if c not in ("project", "owner_type", "distribution_type")]
    present = [c for c in WEEK_ORDER if c in week_cols]

    inflow = inflow.merge(meta, left_on="project", right_on="full_name", how="left")

    # Aggregate weeks → months; present replaces week_cols as the return value
    inflow, present = _weeks_to_months(inflow, present)

    # ── Median-split helper ──────────────────────────────────────────────
    def median_split(series, above_fmt, below_fmt):
        """
        Split a numeric series at its median.
        Returns a string Series with two group labels that include the
        threshold value so plots are self-explanatory.
        """
        med = series.median()
        above = above_fmt.format(med=med)
        below = below_fmt.format(med=med)
        return series.apply(lambda v: above if pd.notna(v) and v >= med else below), med

    # Stars — split at median
    inflow["stars_group"], stars_med = median_split(
        pd.to_numeric(inflow["stars"], errors="coerce"),
        "Stars ≥ {med:.0f}", "Stars < {med:.0f}",
    )

    # Repository age — split at median
    inflow["age_group"], age_med = median_split(
        pd.to_numeric(inflow["age_months"], errors="coerce"),
        "Age ≥ {med:.0f} mo", "Age < {med:.0f} mo",
    )

    # CONTRIBUTING file presence (already binary)
    inflow["contributing_group"] = inflow["has_contributing"].map(
        {True: "Has CONTRIBUTING", False: "No CONTRIBUTING",
         "True": "Has CONTRIBUTING", "False": "No CONTRIBUTING"}
    ).fillna("No CONTRIBUTING")

    # Newcomer labels presence (already binary)
    inflow["newcomer_labels_group"] = inflow["has_newcomer_labels"].map(
        {True: "Has newcomer labels", False: "No newcomer labels",
         "True": "Has newcomer labels", "False": "No newcomer labels"}
    ).fillna("No newcomer labels")

    print(f"  Median split — stars: {stars_med:.0f}  |  age: {age_med:.0f} months")

    return inflow, present


def _save(fig, name):
    for ext in ("png", "eps"):
        p = os.path.join(FIGS_DIR, f"{name}.{ext}")
        fig.savefig(p, dpi=300, bbox_inches="tight")
        print(f"  Saved {p}")
    plt.close(fig)


def _draw_lines(ax, inflow, month_cols, group_col, group_order, title,
                color_offset=0, y_max=None):
    """Draw lines for one stratification onto ax. Returns the data y_max."""
    groups = [g for g in group_order if g in inflow[group_col].values]
    x = range(len(month_cols))
    local_max = 0

    for i, grp in enumerate(groups):
        sub = inflow[inflow[group_col] == grp]
        n_repos = len(sub)
        monthly_total = sub[month_cols].sum(axis=0).values
        local_max = max(local_max, monthly_total.max())
        ax.plot(x, monthly_total, color=PALETTE[color_offset + i], linewidth=2,
                label=f"{grp} (n={n_repos})", zorder=3)

    ax.set_xticks(range(len(month_cols)))
    ax.set_xticklabels(month_cols, rotation=45, ha="right", fontsize=8)
    ax.set_xlabel("Month", fontsize=9)
    ax.set_ylabel("Total Newcomers", fontsize=9)
    ax.set_title(title, fontsize=11, fontweight="bold")
    ax.legend(fontsize=8, framealpha=0.5)
    ax.grid(True, alpha=0.25)
    ax.tick_params(labelsize=8)

    if y_max is not None:
        ax.set_ylim(bottom=0, top=y_max * 1.08)

    return local_max


def plot_combined(inflow, month_cols, group_col, group_order, title, filename):
    """Single chart with one line per bucket (total newcomers per month)."""
    fig, ax = plt.subplots(figsize=(8, 4))
    _draw_lines(ax, inflow, month_cols, group_col, group_order, title)
    fig.tight_layout()
    _save(fig, filename)


def plot_combined_pair(inflow, month_cols,
                       left_col, left_order, left_title,
                       right_col, right_order, right_title,
                       filename):
    """Two-panel figure with shared y-axis scale."""
    fig, (ax_l, ax_r) = plt.subplots(1, 2, figsize=(14, 4), sharey=False)

    y_l = _draw_lines(ax_l, inflow, month_cols, left_col,  left_order,  left_title,  color_offset=0)
    y_r = _draw_lines(ax_r, inflow, month_cols, right_col, right_order, right_title, color_offset=2)

    shared_max = max(y_l, y_r) * 1.08
    ax_l.set_ylim(bottom=0, top=shared_max)
    ax_r.set_ylim(bottom=0, top=shared_max)
    ax_r.set_ylabel("")  # avoid duplicate y-label on right panel

    fig.tight_layout()
    _save(fig, filename)


# ---------------------------------------------------------------------------
# Plot 3: Top-N orgs — ranked bar + time series
# ---------------------------------------------------------------------------

TOP_N = 10


def plot_orgs(inflow, month_cols, filename_bar, filename_ts):
    """
    3a: Horizontal bar chart — top-N orgs by total newcomers
    3b: Small multiples monthly time series for each of those orgs
    """
    inflow["total_newcomers"] = inflow[month_cols].sum(axis=1)
    org_totals = inflow.groupby("org")["total_newcomers"].sum().sort_values(ascending=False)
    top_orgs = org_totals.head(TOP_N)

    # --- 3a: bar chart ---
    fig, ax = plt.subplots(figsize=(5, 4))
    colors = [PALETTE[i % len(PALETTE)] for i in range(len(top_orgs))]
    bars = ax.barh(top_orgs.index[::-1], top_orgs.values[::-1], color=colors[::-1], edgecolor="white")
    ax.set_xlabel("Total Newcomers (52-week window)", fontsize=10)
    ax.set_ylabel("Organization / Owner", fontsize=10)
    ax.set_title(f"Top {TOP_N} Owners by Newcomer Count", fontsize=11, fontweight="bold")
    ax.tick_params(labelsize=9)
    ax.grid(axis="x", alpha=0.3)

    for bar in bars:
        w = bar.get_width()
        ax.text(w + 0.5, bar.get_y() + bar.get_height() / 2,
                f"{int(w)}", va="center", fontsize=8)

    fig.tight_layout()
    _save(fig, filename_bar)

    # --- 3b: small multiples monthly time series ---
    n = len(top_orgs)
    ncols = 2
    nrows = (n + ncols - 1) // ncols

    fig, axes = plt.subplots(nrows, ncols, figsize=(7, 2.2 * nrows), sharey=True)
    axes = np.array(axes).flatten()

    x = range(len(month_cols))
    for i, (org, total) in enumerate(top_orgs.items()):
        ax = axes[i]
        sub = inflow[inflow["org"] == org]
        n_repos = len(sub)

        monthly_total = sub[month_cols].sum(axis=0).values

        ax.plot(x, monthly_total, color=PALETTE[i], linewidth=2, zorder=3)
        ax.fill_between(x, monthly_total, alpha=0.08, color=PALETTE[i])

        ax.set_title(f"{org}  (n={n_repos}, Σ={int(total)})", fontsize=8, fontweight="bold")
        ax.set_xlabel("Month", fontsize=7)
        ax.set_ylabel("Newcomers", fontsize=7)
        ax.tick_params(labelsize=7)
        ax.grid(True, alpha=0.25)

        ax.set_xticks(range(len(month_cols)))
        ax.set_xticklabels(month_cols, rotation=45, ha="right", fontsize=6)

    for j in range(i + 1, len(axes)):
        axes[j].set_visible(False)

    fig.suptitle(f"Newcomer Inflow — Top {TOP_N} Owners", fontsize=11, fontweight="bold", y=1.01)
    fig.tight_layout()
    _save(fig, filename_ts)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    print("Loading inflow data...")
    inflow, month_cols = load_inflow(INFLOW_CSV, FILTERED_CSV)
    print(f"  {len(inflow)} repos × {len(month_cols)} months")

    # Each entry: (print label, group_col, group_order, plot title, filename)
    # group_order controls line drawing order (above-median / has-feature first)
    plots = [
        (
            "Stars (median split)",
            "stars_group",
            sorted([g for g in inflow["stars_group"].unique() if pd.notna(g)],
                   key=lambda s: 0 if "≥" in s else 1),
            "Newcomer Inflow by Repository Stars (median split)",
            "newcomer_inflow_by_stars",
        ),
        (
            "Age (median split)",
            "age_group",
            sorted([g for g in inflow["age_group"].unique() if pd.notna(g)],
                   key=lambda s: 0 if "≥" in s else 1),
            "Newcomer Inflow by Repository Age (median split)",
            "newcomer_inflow_by_age",
        ),
        (
            "CONTRIBUTING file",
            "contributing_group",
            ["Has CONTRIBUTING", "No CONTRIBUTING"],
            "Newcomer Inflow: CONTRIBUTING File Present vs. Absent",
            "newcomer_inflow_by_contributing",
        ),
        (
            "Newcomer labels",
            "newcomer_labels_group",
            ["Has newcomer labels", "No newcomer labels"],
            "Newcomer Inflow: Newcomer Labels Present vs. Absent",
            "newcomer_inflow_by_newcomer_labels",
        ),
    ]

    for i, (label, group_col, group_order, title, filename) in enumerate(plots, 1):
        print(f"\n[Plot {i}] Newcomers over time by {label}...")
        for grp in group_order:
            n = (inflow[group_col] == grp).sum()
            print(f"  {grp}: n={n}")
        plot_combined(inflow, month_cols,
                      group_col=group_col, group_order=group_order,
                      title=title, filename=filename)

    # Combined pair: stars + age (shared y-axis)
    _, stars_col, stars_order, stars_title, _ = plots[0]
    _, age_col,   age_order,   age_title,   _ = plots[1]
    print("\n[Combined] Stars + Age pair plot...")
    plot_combined_pair(
        inflow, month_cols,
        stars_col, stars_order, stars_title,
        age_col,   age_order,   age_title,
        "newcomer_inflow_by_stars_combined",
    )

    # Combined pair: CONTRIBUTING + newcomer labels (shared y-axis)
    _, contrib_col, contrib_order, contrib_title, _ = plots[2]
    _, labels_col,  labels_order,  labels_title,  _ = plots[3]
    print("\n[Combined] CONTRIBUTING + Newcomer labels pair plot...")
    plot_combined_pair(
        inflow, month_cols,
        contrib_col, contrib_order, contrib_title,
        labels_col,  labels_order,  labels_title,
        "newcomer_inflow_by_onboarding_combined",
    )

    print("\nDone. All plots saved to figs/")


if __name__ == "__main__":
    main()
