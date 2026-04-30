#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script 22: Group comparison analysis — newcomer inflow by CONTRIBUTING file
and newcomer-oriented labels.

Compares total newcomer inflow between:
  1. Repos WITH vs. WITHOUT a CONTRIBUTING file   (has_contributing)
  2. Repos WITH vs. WITHOUT newcomer labels        (has_newcomer_labels)

Statistical test : Mann-Whitney U (non-parametric; appropriate for skewed
                   count data with unequal group sizes)
Effect size      : rank-biserial correlation  r = 1 − 2U / (n₁ × n₀)
                   Positive r → the WITH group has higher inflow.
Correction       : Benjamini-Hochberg FDR across all comparisons.

Input:  scripts/tables/inflow.csv
        out/filtered_repo_dataset.csv
Output: out/group_comparison_table.csv
        out/group_comparison_table.txt
        figs/newcomer_inflow_group_comparison.png / .eps
"""

__author__ = "Elijah Phifer"
__contact__ = "elijah.phifer@lsu.edu"

import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats

ROOT        = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INFLOW_CSV  = os.path.join(ROOT, "scripts", "tables", "inflow.csv")
FILTERED_CSV = os.path.join(ROOT, "out", "filtered_repo_dataset.csv")
OUTPUT_CSV  = os.path.join(ROOT, "out", "group_comparison_table.csv")
OUTPUT_TXT  = os.path.join(ROOT, "out", "group_comparison_table.txt")
FIGS_DIR    = os.path.join(ROOT, "figs", "group_comparison")
os.makedirs(FIGS_DIR, exist_ok=True)

ALPHA = 0.05

# Groups to compare: (display_label, column_name, label_with, label_without)
COMPARISONS = [
    (
        "CONTRIBUTING file",
        "has_contributing",
        "Has CONTRIBUTING",
        "No CONTRIBUTING",
    ),
    (
        "Newcomer labels",
        "has_newcomer_labels",
        "Has newcomer labels",
        "No newcomer labels",
    ),
]


# ── Helpers ───────────────────────────────────────────────────────────────────

def bh_correct(p_values):
    """Benjamini-Hochberg FDR correction. Returns adjusted p-values."""
    n = len(p_values)
    order = np.argsort(p_values)
    ranked = np.empty(n)
    ranked[order] = np.arange(1, n + 1)
    adj = np.minimum(1.0, p_values * n / ranked)
    adj_sorted = adj[order]
    for i in range(n - 2, -1, -1):
        adj_sorted[i] = min(adj_sorted[i], adj_sorted[i + 1])
    adj[order] = adj_sorted
    return adj


def sig_stars(p):
    if p < 0.001: return "***"
    if p < 0.01:  return "**"
    if p < 0.05:  return "*"
    return "n.s."


def effect_label(r):
    a = abs(r)
    if a >= 0.50: return "large"
    if a >= 0.30: return "moderate"
    if a >= 0.10: return "small"
    return "negligible"


def iqr(series):
    return series.quantile(0.75) - series.quantile(0.25)


def compare_groups(with_vals, without_vals):
    """
    Run Mann-Whitney U comparing two Series.
    Returns (U, p_raw, r, n_with, n_without).
    """
    U, p = stats.mannwhitneyu(with_vals, without_vals, alternative="two-sided")
    n1, n0 = len(with_vals), len(without_vals)
    # Rank-biserial r: positive = WITH group tends to be higher
    r = 1 - (2 * U) / (n1 * n0)
    return U, p, r, n1, n0


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    # ── Load and merge data ───────────────────────────────────────────────
    print("Loading inflow data...")
    inflow = pd.read_csv(INFLOW_CSV)
    meta_cols = {"project", "owner_type", "distribution_type"}
    week_cols = [c for c in inflow.columns if c not in meta_cols]
    inflow["total_newcomers"] = inflow[week_cols].sum(axis=1)
    inflow = inflow[["project", "total_newcomers"]].rename(columns={"project": "full_name"})

    print("Loading repo metadata...")
    meta = pd.read_csv(FILTERED_CSV)
    meta["full_name"] = meta["Owner"].str.strip() + "/" + meta["Name"].str.strip()

    df = inflow.merge(meta, on="full_name", how="inner")
    print(f"  {len(df)} repos in merged dataset\n")

    # ── Run comparisons ───────────────────────────────────────────────────
    records = []
    raw_ps  = []

    for label, col, lbl_with, lbl_without in COMPARISONS:
        flag = df[col].map({True: True, False: False,
                            "True": True, "False": False})
        with_vals    = df.loc[flag == True,  "total_newcomers"].dropna()
        without_vals = df.loc[flag == False, "total_newcomers"].dropna()

        U, p_raw, r, n1, n0 = compare_groups(with_vals, without_vals)

        records.append({
            "Comparison":          label,
            "Group":               lbl_with,
            "N":                   n1,
            "Median":              round(with_vals.median(), 1),
            "Mean":                round(with_vals.mean(), 2),
            "IQR":                 round(iqr(with_vals), 1),
            "Group_ref":           lbl_without,
            "N_ref":               n0,
            "Median_ref":          round(without_vals.median(), 1),
            "Mean_ref":            round(without_vals.mean(), 2),
            "IQR_ref":             round(iqr(without_vals), 1),
            "U":                   round(U, 1),
            "p_raw":               p_raw,
            "r":                   round(r, 3),
            "effect":              effect_label(r),
        })
        raw_ps.append(p_raw)

        print(f"[{label}]")
        print(f"  {lbl_with:25s}  n={n1:3d}  median={with_vals.median():.1f}  "
              f"mean={with_vals.mean():.2f}  IQR={iqr(with_vals):.1f}")
        print(f"  {lbl_without:25s}  n={n0:3d}  median={without_vals.median():.1f}  "
              f"mean={without_vals.mean():.2f}  IQR={iqr(without_vals):.1f}")
        print(f"  Mann-Whitney U={U:.1f}  p={p_raw:.4f}  r={r:+.3f}  effect={effect_label(r)}\n")

    # ── BH correction ─────────────────────────────────────────────────────
    adj_ps = bh_correct(np.array(raw_ps))
    for rec, p_adj in zip(records, adj_ps):
        rec["p_adj_BH"] = round(p_adj, 4)
        rec["sig"]      = sig_stars(p_adj)

    result_df = pd.DataFrame(records)
    result_df.to_csv(OUTPUT_CSV, index=False)
    print(f"Saved: {OUTPUT_CSV}")

    # ── Formatted text table ──────────────────────────────────────────────
    lines = [
        "Group Comparison: Newcomer Inflow by Repository Characteristics",
        "(Mann-Whitney U; BH-corrected p-values; α = 0.05)",
        "",
        "─" * 90,
        f"{'Comparison':<22} {'Group':<24} {'N':>4}  {'Median':>7}  {'Mean':>7}  "
        f"{'IQR':>6}  {'U':>9}  {'r':>6}  {'p (adj.)':>9}  {'Sig':>5}  {'Effect':>10}",
        "─" * 90,
    ]

    for rec in records:
        p_str = f"{rec['p_adj_BH']:.4f}" if rec["p_adj_BH"] >= 0.0001 else "<.0001"
        # WITH row
        lines.append(
            f"{rec['Comparison']:<22} {rec['Group']:<24} {rec['N']:>4}  "
            f"{rec['Median']:>7.1f}  {rec['Mean']:>7.2f}  {rec['IQR']:>6.1f}  "
            f"{rec['U']:>9.1f}  {rec['r']:>+6.3f}  {p_str:>9}  "
            f"{rec['sig']:>5}  {rec['effect']:>10}"
        )
        # WITHOUT row (reference, no test stats repeated)
        lines.append(
            f"{'':22} {rec['Group_ref']:<24} {rec['N_ref']:>4}  "
            f"{rec['Median_ref']:>7.1f}  {rec['Mean_ref']:>7.2f}  {rec['IQR_ref']:>6.1f}"
        )
        lines.append("")

    lines += [
        "─" * 90,
        "",
        "Significance: * p<.05  ** p<.01  *** p<.001  n.s. = not significant",
        "              (Benjamini-Hochberg FDR correction applied)",
        "Effect size (rank-biserial |r|): negligible <.10, small .10–.29, "
        "moderate .30–.49, large ≥.50",
        "Positive r: the WITH group has higher newcomer inflow than the WITHOUT group.",
    ]

    table_str = "\n".join(lines)
    print("\n" + table_str)
    with open(OUTPUT_TXT, "w", encoding="utf-8") as f:
        f.write(table_str + "\n")
    print(f"\nSaved: {OUTPUT_TXT}")

    # ── Visualization ─────────────────────────────────────────────────────
    _plot_comparison(df, records)


def _plot_comparison(df, records):
    """
    Two-panel box plot: one panel per comparison (CONTRIBUTING / labels).
    Each panel shows the newcomer inflow distribution for the WITH and
    WITHOUT groups side by side.
    """
    fig, axes = plt.subplots(1, 2, figsize=(9, 4.5))

    palette_with    = "#1F618D"   # blue
    palette_without = "#95A5A6"   # grey

    for ax, (label, col, lbl_with, lbl_without), rec in zip(axes, COMPARISONS, records):
        flag = df[col].map({True: True, False: False,
                            "True": True, "False": False})
        with_vals    = df.loc[flag == True,  "total_newcomers"].dropna()
        without_vals = df.loc[flag == False, "total_newcomers"].dropna()

        # Clip at 99th percentile for display only
        p99 = df["total_newcomers"].quantile(0.99)
        data   = [with_vals.clip(upper=p99), without_vals.clip(upper=p99)]
        labels = [
            f"{lbl_with}\n(n={rec['N']})",
            f"{lbl_without}\n(n={rec['N_ref']})",
        ]
        colors = [palette_with, palette_without]

        bp = ax.boxplot(
            data, labels=labels, patch_artist=True, showfliers=False,
            medianprops=dict(color="black", linewidth=2),
            whiskerprops=dict(linewidth=1.5),
            capprops=dict(linewidth=1.5),
        )
        for patch, color in zip(bp["boxes"], colors):
            patch.set_facecolor(color)
            patch.set_alpha(0.75)

        # Annotate with median values
        for i, vals in enumerate([with_vals, without_vals], start=1):
            med = vals.median()
            ax.text(i, med + p99 * 0.02, f"md={med:.1f}",
                    ha="center", va="bottom", fontsize=8, fontweight="bold")

        # Significance banner
        sig = rec["sig"]
        r   = rec["r"]
        ax.set_title(
            f"{label}\n"
            f"U={rec['U']:.0f},  r={r:+.3f},  {sig}",
            fontsize=9, fontweight="bold",
        )
        ax.set_ylabel("Total Newcomers (study window)", fontsize=9)
        ax.grid(axis="y", alpha=0.3)
        ax.tick_params(labelsize=9)

    fig.suptitle(
        "Newcomer Inflow: With vs. Without Onboarding Resources",
        fontsize=11, fontweight="bold",
    )
    fig.tight_layout()

    for ext in ("png", "eps"):
        p = os.path.join(FIGS_DIR, f"newcomer_inflow_group_comparison.{ext}")
        fig.savefig(p, dpi=300, bbox_inches="tight")
        print(f"  Saved {p}")
    plt.close(fig)


if __name__ == "__main__":
    main()
