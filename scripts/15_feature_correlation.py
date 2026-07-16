#!/usr/bin/env python3
# -*- coding: utf-8 -*-

__author__  = "Elijah Phifer"
__contact__ = "elijah.phifer@lsu.edu"

"""
Spearman correlation analysis of candidate features vs total newcomer inflow.

Run this before 15_random_forest_regression.py to guide feature selection.

Inputs:
  scripts/tables/inflow.csv         — weekly newcomer counts per repo
  out/filtered_repo_dataset.csv     — per-repo features

Outputs:
  out/feature_correlation_outcome.csv   — rho + p-value for each feature vs outcome
  figs/feature_corr_heatmap.png/.eps    — pairwise feature correlation heatmap

Notes:
  - 'main_language' is derived from the first entry in the 'languages' column
    and label-encoded for rank-based correlation. Interpret with caution since
    alphabetic encoding imposes an arbitrary ordering on a nominal variable.
"""

import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.stats import spearmanr
from sklearn.preprocessing import LabelEncoder

# ─── paths ────────────────────────────────────────────────────────────────────
SCRIPT_DIR   = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT    = os.path.join(SCRIPT_DIR, "..")
INFLOW_CSV   = os.path.join(SCRIPT_DIR, "tables", "inflow.csv")
FEATURES_CSV = os.path.join(REPO_ROOT, "out", "filtered_repo_dataset.csv")
OUT_CSV      = os.path.join(REPO_ROOT, "out", "feature_correlation_outcome.csv")
FIGS_DIR     = os.path.join(REPO_ROOT, "figs")

HIGH_CORR_THRESHOLD = 0.7  # pairs at or above this are flagged as highly correlated

# ─── feature definitions ──────────────────────────────────────────────────────
# (internal_col, display_label)
FEATURE_META = [
    ("num_stars",           "# of Stars"),
    ("time_to_merge",       "Time to Merge (days)"),
    ("num_languages",       "# of Languages"),
    ("age_months",          "Age (months)"),
    ("num_integrators",     "# of Integrators"),
    ("main_language",       "Main Language"),
    ("has_contributing",    "Has CONTRIBUTING"),
    ("has_issue_template",  "Has Issue Template"),
    ("owner_type_enc",      "Owner Type"),
    ("has_license",         "Has License"),
    ("has_pr_template",     "Has PR Template"),
    ("has_code_of_conduct", "Has Code of Conduct"),
    ("num_forks",           "# of Forks"),
    ("has_newcomer_labels", "Has Good First Issue Label"),
    ("has_wiki",            "Has Wiki"),
]


def load_inflow_totals(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    meta_cols = {"project", "owner_type", "distribution_type"}
    week_cols = [c for c in df.columns if c not in meta_cols]
    df["total_newcomers"] = pd.to_numeric(
        df[week_cols].stack(), errors="coerce"
    ).unstack().sum(axis=1)
    return df[["project", "total_newcomers"]]


def load_features(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, low_memory=False)
    df["project"] = df["Owner"] + "/" + df["Name"]

    # Numeric
    df["num_stars"]       = pd.to_numeric(df["Number of stars"], errors="coerce")
    df["time_to_merge"]   = pd.to_numeric(df["Average time to merge a pull request (days)"], errors="coerce")
    df["age_months"]      = pd.to_numeric(df["Repository age (months)"], errors="coerce")
    df["num_forks"]       = pd.to_numeric(df["Number of forks"], errors="coerce")
    df["num_integrators"]  = pd.to_numeric(df["integrators_count"], errors="coerce")

    # Derived: number of languages
    df["num_languages"] = df["languages"].apply(
        lambda x: len([s for s in str(x).split(";") if s.strip()])
        if pd.notna(x) and str(x).strip() not in ("", "nan") else 0
    )

    # Derived: main language — first entry, label-encoded
    df["_main_lang_raw"] = df["languages"].apply(
        lambda x: str(x).split(";")[0].strip()
        if pd.notna(x) and str(x).strip() not in ("", "nan") else "unknown"
    )
    le = LabelEncoder()
    df["main_language"] = le.fit_transform(df["_main_lang_raw"])

    # Boolean features → 0/1
    for col in ["has_contributing", "has_issue_template",
                "has_pr_template", "has_code_of_conduct", "has_newcomer_labels", "has_wiki"]:
        df[col] = df[col].apply(
            lambda x: 1 if str(x).strip().lower() in ("true", "1", "yes") else 0
        )

    # Derived: has_license
    df["has_license"] = df["License"].apply(
        lambda x: 1 if pd.notna(x) and str(x).strip() not in ("", "nan", "None") else 0
    )

    # Categorical: owner_type → Organization=1, User=0
    df["owner_type_enc"] = df["owner_type"].apply(
        lambda x: 1 if str(x).strip() == "Organization" else 0
    )

    return df


def sig_stars(p: float) -> str:
    if p < 0.001: return "***"
    if p < 0.01:  return "**"
    if p < 0.05:  return "*"
    return "ns"


def main():
    os.makedirs(FIGS_DIR, exist_ok=True)
    os.makedirs(os.path.join(REPO_ROOT, "out"), exist_ok=True)

    inflow   = load_inflow_totals(INFLOW_CSV)
    features = load_features(FEATURES_CSV)
    df = inflow.merge(features, on="project", how="inner")
    print(f"Repositories after merge: {len(df)}\n")


    feat_cols  = [m[0] for m in FEATURE_META]
    feat_label = {m[0]: m[1] for m in FEATURE_META}
    outcome    = df["total_newcomers"].to_numpy(dtype=float)

    # ── Spearman: each feature vs total newcomers ────────────────────────────
    print("=" * 68)
    print("SPEARMAN CORRELATION — Feature vs Total Newcomers")
    print("=" * 68)
    print(f"  {'Feature':<43} {'rho':>7}  {'p-value':>9}  sig")
    print("  " + "-" * 64)

    rows = []
    for col in feat_cols:
        x = pd.to_numeric(df[col], errors="coerce").to_numpy(dtype=float)
        valid = ~(np.isnan(x) | np.isnan(outcome))
        if valid.sum() < 10:
            print(f"  {'[SKIP] ' + feat_label[col]:<43}  insufficient data")
            continue
        rho, pval = spearmanr(x[valid], outcome[valid])
        sig = sig_stars(pval)
        print(f"  {feat_label[col]:<43} {rho:>+7.3f}  {pval:>9.4f}  {sig}")
        rows.append({"Feature": feat_label[col], "col": col,
                     "rho": round(rho, 4), "p_value": round(pval, 6), "sig": sig})

    results_df = pd.DataFrame(rows).sort_values("rho", key=abs, ascending=False)
    results_df[["Feature", "rho", "p_value", "sig"]].to_csv(OUT_CSV, index=False)
    print(f"\nSaved: {OUT_CSV}")

    # ── Pairwise Spearman correlation matrix ─────────────────────────────────
    valid_cols  = results_df["col"].tolist()
    valid_labels= [feat_label[c] for c in valid_cols]

    X = df[valid_cols].apply(pd.to_numeric, errors="coerce")
    corr_matrix = X.corr(method="spearman")

    # Flag highly correlated pairs
    print(f"\n{'='*68}")
    print(f"HIGHLY CORRELATED FEATURE PAIRS  (|rho| >= {HIGH_CORR_THRESHOLD})")
    print(f"{'='*68}")
    found = False
    n = len(valid_cols)
    for i in range(n):
        for j in range(i + 1, n):
            val = corr_matrix.iloc[i, j]
            if abs(val) >= HIGH_CORR_THRESHOLD:
                print(f"  {valid_labels[i]}  <->  {valid_labels[j]}:  rho = {val:+.3f}")
                found = True
    if not found:
        print(f"  No pairs with |rho| >= {HIGH_CORR_THRESHOLD} found.")

    # ── Heatmap ───────────────────────────────────────────────────────────────
    rho_vals = corr_matrix.values
    fig, ax = plt.subplots(figsize=(11, 9))
    im = ax.imshow(rho_vals, cmap="RdBu_r", vmin=-1, vmax=1, aspect="auto")
    cbar = plt.colorbar(im, ax=ax, shrink=0.8)
    cbar.set_label("Spearman ρ", fontsize=10)

    ax.set_xticks(range(n))
    ax.set_yticks(range(n))
    ax.set_xticklabels(valid_labels, rotation=45, ha="right", fontsize=8)
    ax.set_yticklabels(valid_labels, fontsize=8)

    for i in range(n):
        for j in range(n):
            val = rho_vals[i, j]
            if not np.isnan(val):
                text_col = "white" if abs(val) > 0.55 else "black"
                ax.text(j, i, f"{val:.2f}", ha="center", va="center",
                        fontsize=6.5, color=text_col)

    ax.set_title("Pairwise Spearman Correlation — Candidate Features", fontsize=11, pad=14)
    plt.tight_layout()

    out_png = os.path.join(FIGS_DIR, "feature_corr_heatmap.png")
    out_eps = os.path.join(FIGS_DIR, "feature_corr_heatmap.eps")
    plt.savefig(out_png, dpi=300, bbox_inches="tight")
    plt.savefig(out_eps, bbox_inches="tight")
    print(f"\nSaved: {out_png}")
    print(f"Saved: {out_eps}")
    plt.close()


if __name__ == "__main__":
    main()
