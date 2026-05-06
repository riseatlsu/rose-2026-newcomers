#!/usr/bin/env python
# -*- coding: utf-8 -*-

__author__  = "Elijah Phifer"
__contact__ = "elijah.phifer@lsu.edu"

"""
Random Forest regression to identify features that best predict
total newcomer inflow per repository over the study window.

Inputs:
  scripts/tables/inflow.csv         — weekly newcomer counts per repo
  out/filtered_repo_dataset.csv     — per-repo features

Outputs:
  out/rf_feature_importances.csv    — MDI + permutation importances
  figs/rf_feature_importances.png
  figs/rf_feature_importances.eps
"""

import os
import re
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches

from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import cross_validate, KFold
from sklearn.inspection import permutation_importance
from sklearn.preprocessing import LabelEncoder

# ─── paths ────────────────────────────────────────────────────────────────────
SCRIPT_DIR   = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT    = os.path.join(SCRIPT_DIR, "..")
INFLOW_CSV   = os.path.join(SCRIPT_DIR, "tables", "inflow.csv")
FEATURES_CSV = os.path.join(REPO_ROOT,  "out", "filtered_repo_dataset.csv")
OUT_CSV      = os.path.join(REPO_ROOT,  "out", "rf_feature_importances.csv")
FIGS_DIR     = os.path.join(REPO_ROOT,  "figs")

# ─── feature columns to include ───────────────────────────────────────────────
NUMERIC_FEATURES = [
    "Number of stars",
    "Number of forks",
    "Number of open issues",
    "contributors_count",
    "commits_count",
    "Number of pull requests open",
    "Number of pull requests merged",
    "Number of pull requests closed",
    "Number of issues open",
    "Number of issues closed",
    "Average time to close a pull request (days)",
    "Average time to close an issue (days)",
    "Average number of commits per month",
    "Average number of forks per month",
    "Average number of stars per month",
    "Size of README (KB)",
    "Size of CONTRIBUTING (KB)",
    "Size of CODE_OF_CONDUCT (KB)",
    "Repository age (months)",
    "Repository Size",
]

BOOLEAN_FEATURES = [
    "has_readme",
    "has_contributing",
    "has_code_of_conduct",
    "has_pr_template",
    "has_issue_template",
    "has_newcomer_labels",
]

CATEGORICAL_FEATURES = [
    "owner_type",   # Organization / User
]

ALL_FEATURES = NUMERIC_FEATURES + BOOLEAN_FEATURES + CATEGORICAL_FEATURES


# ─── helpers ──────────────────────────────────────────────────────────────────
def is_week_col(col: str) -> bool:
    """Detect tuple-style week columns like "(18, 2025)"."""
    return bool(re.match(r"^\(\d+,\s*\d+\)$", str(col).strip()))


def load_target(path: str) -> pd.Series:
    df = pd.read_csv(path, dtype=str)
    week_cols = [c for c in df.columns if is_week_col(c)]
    df["project"] = df["project"].str.strip()
    df[week_cols] = df[week_cols].apply(pd.to_numeric, errors="coerce").fillna(0)
    totals = df[week_cols].sum(axis=1)
    return pd.Series(totals.values, index=df["project"], name="total_newcomers")


def load_features(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str)
    # Build full_name key matching inflow.csv "owner/repo" format
    df["_key"] = (df["Owner"].str.strip() + "/" + df["Name"].str.strip())
    df = df.set_index("_key")

    # Coerce numeric columns
    for col in NUMERIC_FEATURES:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # Coerce boolean columns (True/False strings → 1/0)
    for col in BOOLEAN_FEATURES:
        if col in df.columns:
            df[col] = df[col].map(
                lambda v: 1 if str(v).strip().lower() in ("true", "1", "yes") else 0
            )

    # Encode categorical columns
    for col in CATEGORICAL_FEATURES:
        if col in df.columns:
            df[col] = LabelEncoder().fit_transform(df[col].fillna("Unknown"))

    return df


# ─── main ─────────────────────────────────────────────────────────────────────
def main():
    os.makedirs(FIGS_DIR, exist_ok=True)

    # Load and join
    y_series  = load_target(INFLOW_CSV)
    feat_df   = load_features(FEATURES_CSV)

    present_features = [f for f in ALL_FEATURES if f in feat_df.columns]
    missing = [f for f in ALL_FEATURES if f not in feat_df.columns]
    if missing:
        print(f"[WARN] Feature columns not found (skipped): {missing}")

    joined = feat_df[present_features].join(y_series, how="inner")
    joined = joined.dropna(subset=["total_newcomers"])

    # Impute remaining NaN with column median
    joined[present_features] = joined[present_features].apply(
        lambda col: col.fillna(col.median())
    )

    X = joined[present_features].values
    y = joined["total_newcomers"].values

    print(f"\n[INFO] Dataset: {len(joined)} repositories, {len(present_features)} features")
    print(f"[INFO] Target — mean={y.mean():.1f}, median={np.median(y):.1f}, max={y.max():.0f}")

    # ── cross-validated performance ───────────────────────────────────────────
    rf = RandomForestRegressor(n_estimators=500, random_state=42, n_jobs=-1)
    cv  = KFold(n_splits=5, shuffle=True, random_state=42)
    cv_results = cross_validate(rf, X, y, cv=cv,
                                scoring=["r2", "neg_mean_absolute_error"],
                                return_estimator=True)

    r2_scores  = cv_results["test_r2"]
    mae_scores = -cv_results["test_neg_mean_absolute_error"]
    print(f"\n[CV] R²  = {r2_scores.mean():.3f} ± {r2_scores.std():.3f}")
    print(f"[CV] MAE = {mae_scores.mean():.2f} ± {mae_scores.std():.2f}")

    # ── MDI importances (mean over CV folds) ─────────────────────────────────
    mdi_matrix = np.stack([est.feature_importances_ for est in cv_results["estimator"]])
    mdi_mean   = mdi_matrix.mean(axis=0)
    mdi_std    = mdi_matrix.std(axis=0)

    # ── permutation importances (on full fit) ─────────────────────────────────
    rf_full = RandomForestRegressor(n_estimators=500, random_state=42, n_jobs=-1)
    rf_full.fit(X, y)
    perm = permutation_importance(rf_full, X, y, n_repeats=30,
                                  random_state=42, n_jobs=-1)
    perm_mean = perm.importances_mean
    perm_std  = perm.importances_std

    # ── save CSV ──────────────────────────────────────────────────────────────
    importance_df = pd.DataFrame({
        "feature":      present_features,
        "mdi_mean":     mdi_mean,
        "mdi_std":      mdi_std,
        "perm_mean":    perm_mean,
        "perm_std":     perm_std,
    }).sort_values("mdi_mean", ascending=False)

    importance_df.to_csv(OUT_CSV, index=False)
    print(f"\n[OK] Importances saved to: {OUT_CSV}")
    print("\nTop 10 features by MDI:")
    print(importance_df.head(10).to_string(index=False))

    # ── plot ──────────────────────────────────────────────────────────────────
    _save_plot(importance_df, present_features, r2_scores, mae_scores)


def _save_plot(importance_df, feature_names, r2_scores, mae_scores):
    top_n   = min(15, len(importance_df))
    top_mdi = importance_df.head(top_n).copy()

    # Sort perm by perm_mean for right panel, same feature subset
    top_perm = importance_df.set_index("feature").loc[top_mdi["feature"]].copy()
    top_perm = top_perm.sort_values("perm_mean", ascending=False)

    color_mdi  = "#4E79A7"
    color_perm = "#F28E2B"

    def _make_panel(ax, names, means, stds, color, title, xlabel):
        y_pos = np.arange(len(names))
        ax.barh(y_pos, means, xerr=stds, color=color, edgecolor="black",
                linewidth=0.8, error_kw=dict(elinewidth=0.8, capsize=3))
        ax.set_yticks(y_pos)
        ax.set_yticklabels(names, fontsize=8)
        ax.invert_yaxis()
        ax.set_xlabel(xlabel, fontsize=9)
        ax.set_title(title, fontsize=10, fontweight="bold")
        ax.tick_params(axis="x", labelsize=8)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))

    _make_panel(ax1,
                top_mdi["feature"].tolist(),
                top_mdi["mdi_mean"].tolist(),
                top_mdi["mdi_std"].tolist(),
                color_mdi,
                "MDI Feature Importance\n(mean decrease impurity, 5-fold CV)",
                "Mean Importance")

    _make_panel(ax2,
                top_perm.index.tolist(),
                top_perm["perm_mean"].tolist(),
                top_perm["perm_std"].tolist(),
                color_perm,
                "Permutation Feature Importance\n(full-fit, 30 repeats)",
                "Mean Importance Decrease")

    subtitle = (f"RandomForest (500 trees) | 5-fold CV  "
                f"R² = {r2_scores.mean():.3f} ± {r2_scores.std():.3f}  "
                f"MAE = {mae_scores.mean():.1f} ± {mae_scores.std():.1f}")

    fig.suptitle(subtitle, fontsize=8, y=1.01)
    plt.tight_layout()

    png_path = os.path.join(FIGS_DIR, "rf_feature_importances.png")
    eps_path = os.path.join(FIGS_DIR, "rf_feature_importances.eps")

    fig.savefig(png_path, dpi=150, bbox_inches="tight")
    fig.savefig(eps_path, format="eps", bbox_inches="tight")
    plt.close(fig)

    print(f"[OK] Plot saved to: {png_path}")
    print(f"[OK] Plot saved to: {eps_path}")


if __name__ == "__main__":
    main()
