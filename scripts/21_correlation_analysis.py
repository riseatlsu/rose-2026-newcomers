#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script 21: Correlational analysis — repository characteristics vs. newcomer inflow.

Computes Spearman rank correlations between per-repo features and total
newcomer inflow over the study window. Applies Benjamini-Hochberg (FDR)
correction for multiple comparisons.

Input:  scripts/tables/inflow.csv
        out/filtered_repo_dataset.csv
Output: out/correlation_table.csv   (machine-readable)
        out/correlation_table.txt   (paper-ready formatted table)
"""

__author__ = "Elijah Phifer"
__contact__ = "elijah.phifer@lsu.edu"

import os
import numpy as np
import pandas as pd
from scipy import stats

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INFLOW_CSV  = os.path.join(ROOT, "scripts", "tables", "inflow.csv")
FILTERED_CSV = os.path.join(ROOT, "out", "filtered_repo_dataset.csv")
OUTPUT_CSV  = os.path.join(ROOT, "out", "correlation_table.csv")
OUTPUT_TXT  = os.path.join(ROOT, "out", "correlation_table.txt")

# ── Variable definitions ────────────────────────────────────────────────────
# Each entry: (display_label, column_in_filtered_csv, transform)
# transform: None | "bool" (True/False -> 1/0) | "org" (org/user -> 1/0)
VARIABLES = [
    # Popularity / reach
    ("Stars",                       "Number of stars",                           None),
    ("Forks",                       "Number of forks",                           None),
    ("Watchers",                    "watchers_count",                            None),
    # Community / activity
    ("Contributors",                "contributors_count",                        None),
    ("Commits (total)",             "commits_count",                             None),
    ("Avg. commits / month",        "Average number of commits per month",       None),
    ("Open issues",                 "Number of open issues",                     None),
    ("Closed issues",               "Number of issues closed",                   None),
    ("Merged PRs",                  "Number of pull requests merged",            None),
    ("Avg. PR close time (days)",   "Average time to close a pull request (days)", None),
    # Repository maturity
    ("Repository age (months)",     "Repository age (months)",                   None),
    # Documentation / onboarding infrastructure
    ("Has README",                  "has_readme",                                "bool"),
    ("Has CONTRIBUTING",            "has_contributing",                          "bool"),
    ("Has Code of Conduct",         "has_code_of_conduct",                       "bool"),
    ("Has issue template",          "has_issue_template",                        "bool"),
    ("Has PR template",             "has_pr_template",                           "bool"),
    ("Has newcomer labels",         "has_newcomer_labels",                       "bool"),
    ("README size (KB)",            "Size of README (KB)",                       None),
    ("CONTRIBUTING size (KB)",      "Size of CONTRIBUTING (KB)",                 None),
    # Governance
    ("Is organization",             "owner_type",                                "org"),
]

ALPHA = 0.05


# ── Helpers ──────────────────────────────────────────────────────────────────

def bh_correct(p_values):
    """
    Benjamini-Hochberg FDR correction.
    Returns adjusted p-values (same length and order as input).
    """
    n = len(p_values)
    order = np.argsort(p_values)
    ranked = np.empty(n)
    ranked[order] = np.arange(1, n + 1)

    adj = np.minimum(1.0, p_values * n / ranked)
    # Make monotone: adjusted p for rank i = min(adj[i..n])
    adj_sorted = adj[order]
    for i in range(n - 2, -1, -1):
        adj_sorted[i] = min(adj_sorted[i], adj_sorted[i + 1])
    adj[order] = adj_sorted
    return adj


def sig_stars(p_adj):
    if p_adj < 0.001:
        return "***"
    if p_adj < 0.01:
        return "**"
    if p_adj < 0.05:
        return "*"
    return ""


def effect_size_label(rho):
    """Cohen (1988) / Dancey & Reidy guidelines for Spearman ρ."""
    a = abs(rho)
    if a >= 0.5:
        return "large"
    if a >= 0.3:
        return "moderate"
    if a >= 0.1:
        return "small"
    return "negligible"


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    # ── Load inflow and compute total newcomers per repo ──────────────────
    print("Loading inflow data...")
    inflow = pd.read_csv(INFLOW_CSV)
    meta_cols = {"project", "owner_type", "distribution_type"}
    week_cols = [c for c in inflow.columns if c not in meta_cols]
    inflow["total_newcomers"] = inflow[week_cols].sum(axis=1)
    inflow = inflow[["project", "total_newcomers"]].rename(columns={"project": "full_name"})
    print(f"  {len(inflow)} repos; total newcomers range "
          f"{inflow['total_newcomers'].min():.0f}–{inflow['total_newcomers'].max():.0f}")

    # ── Load repo metadata ────────────────────────────────────────────────
    print("Loading repo metadata...")
    meta = pd.read_csv(FILTERED_CSV)
    meta["full_name"] = meta["Owner"].str.strip() + "/" + meta["Name"].str.strip()

    # ── Merge ─────────────────────────────────────────────────────────────
    df = inflow.merge(meta, on="full_name", how="inner")
    print(f"  {len(df)} repos after merge")

    # ── Build analysis columns ────────────────────────────────────────────
    y = df["total_newcomers"]

    results = []
    for label, col, transform in VARIABLES:
        if col not in df.columns:
            print(f"  [SKIP] column not found: '{col}'")
            continue

        x_raw = df[col].copy()

        if transform == "bool":
            x_raw = x_raw.map({"True": 1, "False": 0, True: 1, False: 0})
        elif transform == "org":
            x_raw = x_raw.map({"Organization": 1, "User": 0})

        x_raw = pd.to_numeric(x_raw, errors="coerce")

        # Align on non-null pairs
        mask = x_raw.notna() & y.notna()
        x = x_raw[mask]
        yv = y[mask]
        n = mask.sum()

        if n < 10:
            print(f"  [SKIP] too few valid pairs ({n}) for: {label}")
            continue

        rho, p = stats.spearmanr(x, yv)

        results.append({
            "Variable": label,
            "N": n,
            "Spearman_rho": round(rho, 3),
            "p_value": p,
            "median": round(x.median(), 2),
            "mean": round(x.mean(), 2),
        })

    if not results:
        print("No valid results computed.")
        return

    result_df = pd.DataFrame(results)

    # ── Multiple-comparison correction ────────────────────────────────────
    result_df["p_adj_BH"] = bh_correct(result_df["p_value"].values)
    result_df["sig"] = result_df["p_adj_BH"].apply(sig_stars)
    result_df["effect"] = result_df["Spearman_rho"].apply(effect_size_label)

    # Sort by absolute rho descending
    result_df = result_df.sort_values("Spearman_rho", key=abs, ascending=False).reset_index(drop=True)

    # ── Save CSV ──────────────────────────────────────────────────────────
    result_df.to_csv(OUTPUT_CSV, index=False)
    print(f"\nSaved: {OUTPUT_CSV}")

    # ── Print formatted table ─────────────────────────────────────────────
    header = (
        f"{'Variable':<35} {'N':>5}  {'ρ':>7}  {'p (adj.)':>10}  {'Sig':>4}  {'Effect':>10}"
    )
    sep = "-" * len(header)

    lines = [
        "Spearman Correlations: Repository Characteristics vs. Total Newcomer Inflow",
        f"(BH-corrected p-values; α = {ALPHA})",
        "",
        sep,
        header,
        sep,
    ]

    for _, row in result_df.iterrows():
        p_str = f"{row['p_adj_BH']:.4f}" if row["p_adj_BH"] >= 0.0001 else "<.0001"
        lines.append(
            f"{row['Variable']:<35} {row['N']:>5}  {row['Spearman_rho']:>+7.3f}  "
            f"{p_str:>10}  {row['sig']:>4}  {row['effect']:>10}"
        )

    lines += [
        sep,
        "",
        "Significance: * p<.05  ** p<.01  *** p<.001  (Benjamini-Hochberg FDR)",
        "Effect size (|ρ|): negligible <.10, small .10–.29, moderate .30–.49, large ≥.50",
        "",
        f"Dependent variable: total newcomers per repo over the study window",
        f"  Mean  = {y.mean():.2f}   Median = {y.median():.1f}   "
        f"SD = {y.std():.2f}   Range = {y.min():.0f}–{y.max():.0f}",
    ]

    table_str = "\n".join(lines)
    print("\n" + table_str)

    with open(OUTPUT_TXT, "w", encoding="utf-8") as f:
        f.write(table_str + "\n")
    print(f"\nSaved: {OUTPUT_TXT}")


if __name__ == "__main__":
    main()
