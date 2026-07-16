#!/usr/bin/env python
# -*- coding: utf-8 -*-

__author__  = "Elijah Phifer"
__contact__ = "elijah.phifer@lsu.edu"

"""
Random Forest regression to identify features that best predict
total newcomer inflow per repository over the study window.

Inputs:
  scripts/tables/inflow.csv         — weekly newcomer counts per repo
  scripts/tables/rf_features.json   — selected feature definitions
  out/filtered_repo_dataset.csv     — per-repo features

Outputs:
  out/rf_feature_importances.csv    — MDI + permutation importances
  figs/rf_feature_importances.png
  figs/rf_feature_importances.eps
"""

import os
import re
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from sklearn.ensemble import RandomForestRegressor, RandomForestClassifier
from sklearn.model_selection import cross_validate, cross_val_predict, KFold
from sklearn.inspection import permutation_importance
from sklearn.preprocessing import LabelEncoder
from sklearn.metrics import (precision_score, recall_score, f1_score,
                             accuracy_score, classification_report)

# ─── paths ────────────────────────────────────────────────────────────────────
SCRIPT_DIR       = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT        = os.path.join(SCRIPT_DIR, "..")
INFLOW_CSV       = os.path.join(SCRIPT_DIR, "tables", "inflow.csv")
FEATURES_CSV     = os.path.join(REPO_ROOT,  "out", "filtered_repo_dataset.csv")
RF_FEATURES_JSON = os.path.join(SCRIPT_DIR, "tables", "rf_features.json")
OUT_CSV          = os.path.join(REPO_ROOT,  "out", "rf_feature_importances.csv")
OUT_METRICS_CSV  = os.path.join(REPO_ROOT,  "out", "rf_classification_metrics.csv")
FIGS_DIR         = os.path.join(REPO_ROOT,  "figs")


# ─── helpers ──────────────────────────────────────────────────────────────────
def load_rf_features() -> tuple[list[str], dict[str, str]]:
    """Return (feature_cols, col_to_label) from rf_features.json."""
    with open(RF_FEATURES_JSON, "r", encoding="utf-8") as f:
        entries = json.load(f)
    cols   = [e["col"]   for e in entries]
    labels = {e["col"]: e["label"] for e in entries}
    return cols, labels


def is_week_col(col: str) -> bool:
    return bool(re.match(r"^\(\d+,\s*\d+\)$", str(col).strip()))


def load_target(path: str) -> pd.Series:
    df = pd.read_csv(path, dtype=str)
    week_cols = [c for c in df.columns if is_week_col(c)]
    df["project"] = df["project"].str.strip()
    df[week_cols] = df[week_cols].apply(pd.to_numeric, errors="coerce").fillna(0)
    totals = df[week_cols].sum(axis=1)
    return pd.Series(totals.values, index=df["project"], name="total_newcomers")


def load_features(path: str, feature_cols: list[str]) -> pd.DataFrame:
    df = pd.read_csv(path, low_memory=False)
    df["project"] = df["Owner"].str.strip() + "/" + df["Name"].str.strip()
    df = df.set_index("project")

    # Numeric derivations
    df["num_stars"]        = pd.to_numeric(df["Number of stars"], errors="coerce")
    df["time_to_merge"]    = pd.to_numeric(df["Average time to merge a pull request (days)"], errors="coerce")
    df["age_months"]       = pd.to_numeric(df["Repository age (months)"], errors="coerce")
    df["num_forks"]        = pd.to_numeric(df["Number of forks"], errors="coerce")
    df["num_contributors"] = pd.to_numeric(df["contributors_count"], errors="coerce")
    df["num_integrators"]  = pd.to_numeric(df["integrators_count"], errors="coerce")

    # Derived: number of languages
    df["num_languages"] = df["languages"].apply(
        lambda x: len([s for s in str(x).split(";") if s.strip()])
        if pd.notna(x) and str(x).strip() not in ("", "nan") else 0
    )

    # Derived: main language (first entry, label-encoded)
    df["_main_lang_raw"] = df["languages"].apply(
        lambda x: str(x).split(";")[0].strip()
        if pd.notna(x) and str(x).strip() not in ("", "nan") else "unknown"
    )
    le = LabelEncoder()
    df["main_language"] = le.fit_transform(df["_main_lang_raw"])

    # Boolean features → 0/1
    for col in ["has_readme", "has_wiki", "has_contributing", "has_issue_template",
                "has_pr_template", "has_code_of_conduct", "has_newcomer_labels"]:
        if col in df.columns:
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


# ─── main ─────────────────────────────────────────────────────────────────────
def main():
    os.makedirs(FIGS_DIR, exist_ok=True)

    feature_cols, col_to_label = load_rf_features()
    print(f"[INFO] Loaded {len(feature_cols)} features from rf_features.json")

    y_series = load_target(INFLOW_CSV)
    feat_df  = load_features(FEATURES_CSV, feature_cols)

    present = [c for c in feature_cols if c in feat_df.columns]
    missing = [c for c in feature_cols if c not in feat_df.columns]
    if missing:
        print(f"[WARN] Feature columns not found (skipped): {missing}")

    joined = feat_df[present].join(y_series, how="inner")
    joined = joined.dropna(subset=["total_newcomers"])

    joined[present] = joined[present].apply(
        lambda col: col.fillna(col.median())
    )

    X = joined[present].values
    y = joined["total_newcomers"].values

    print(f"[INFO] Dataset: {len(joined)} repositories, {len(present)} features")
    print(f"[INFO] Target — mean={y.mean():.1f}, median={np.median(y):.1f}, max={y.max():.0f}")

    # ── cross-validated performance ───────────────────────────────────────────
    rf = RandomForestRegressor(n_estimators=500, random_state=42, n_jobs=-1)
    cv = KFold(n_splits=5, shuffle=True, random_state=42)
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
    perm      = permutation_importance(rf_full, X, y, n_repeats=30,
                                       random_state=42, n_jobs=-1)
    perm_mean = perm.importances_mean
    perm_std  = perm.importances_std

    # ── save CSV ──────────────────────────────────────────────────────────────
    labels = [col_to_label.get(c, c) for c in present]

    importance_df = pd.DataFrame({
        "feature":   labels,
        "col":       present,
        "mdi_mean":  mdi_mean,
        "mdi_std":   mdi_std,
        "perm_mean": perm_mean,
        "perm_std":  perm_std,
    }).sort_values("mdi_mean", ascending=False)

    importance_df.to_csv(OUT_CSV, index=False)
    print(f"\n[OK] Importances saved to: {OUT_CSV}")
    print("\nTop 10 features by MDI:")
    print(importance_df[["feature", "mdi_mean", "perm_mean"]].head(10).to_string(index=False))

    # ── classification evaluation (precision / recall / F1) ──────────────────
    _classification_evaluation(X, y, cv)

    # ── plot ──────────────────────────────────────────────────────────────────
    _save_plot(importance_df, r2_scores, mae_scores)


def _classification_evaluation(X, y, cv):
    """Binarize target at median and evaluate with RandomForestClassifier.

    Reports per-fold and summary precision, recall, F1, and accuracy, saved
    to out/rf_classification_metrics.csv and printed as a formatted table.
    """
    median = np.median(y)
    y_class = (y > median).astype(int)
    class_names = [f"Low (≤{median:.0f})", f"High (>{median:.0f})"]

    print(f"\n{'='*60}")
    print(f"CLASSIFICATION EVALUATION  (threshold: median = {median:.0f})")
    print(f"  Low inflow  (label 0): {(y_class == 0).sum()} repos")
    print(f"  High inflow (label 1): {(y_class == 1).sum()} repos")
    print(f"{'='*60}")

    clf = RandomForestClassifier(n_estimators=500, random_state=42, n_jobs=-1)

    # Per-fold metrics
    rows = []
    for fold_idx, (train_idx, test_idx) in enumerate(cv.split(X, y_class), start=1):
        X_tr, X_te = X[train_idx], X[test_idx]
        y_tr, y_te = y_class[train_idx], y_class[test_idx]
        clf.fit(X_tr, y_tr)
        y_pred = clf.predict(X_te)
        rows.append({
            "Fold":      fold_idx,
            "Precision": precision_score(y_te, y_pred, average="weighted", zero_division=0),
            "Recall":    recall_score(y_te, y_pred, average="weighted", zero_division=0),
            "F1-Score":  f1_score(y_te, y_pred, average="weighted", zero_division=0),
            "Accuracy":  accuracy_score(y_te, y_pred),
        })

    metrics_df = pd.DataFrame(rows)

    # Summary row
    summary = {
        "Fold":      "Mean ± Std",
        "Precision": f"{metrics_df['Precision'].mean():.3f} ± {metrics_df['Precision'].std():.3f}",
        "Recall":    f"{metrics_df['Recall'].mean():.3f} ± {metrics_df['Recall'].std():.3f}",
        "F1-Score":  f"{metrics_df['F1-Score'].mean():.3f} ± {metrics_df['F1-Score'].std():.3f}",
        "Accuracy":  f"{metrics_df['Accuracy'].mean():.3f} ± {metrics_df['Accuracy'].std():.3f}",
    }

    # Print table
    header = f"  {'Fold':<12} {'Precision':>10} {'Recall':>10} {'F1-Score':>10} {'Accuracy':>10}"
    print(header)
    print("  " + "-" * (len(header) - 2))
    for _, r in metrics_df.iterrows():
        print(f"  {int(r['Fold']):<12} {r['Precision']:>10.3f} {r['Recall']:>10.3f} "
              f"{r['F1-Score']:>10.3f} {r['Accuracy']:>10.3f}")
    print("  " + "-" * (len(header) - 2))
    print(f"  {summary['Fold']:<12} {summary['Precision']:>10} {summary['Recall']:>10} "
          f"{summary['F1-Score']:>10} {summary['Accuracy']:>10}")

    # Full OOF classification report
    y_oof = cross_val_predict(clf, X, y_class, cv=cv)
    print(f"\nClassification Report (out-of-fold predictions):")
    print(classification_report(y_class, y_oof, target_names=class_names))

    # Save CSV (numeric rows + summary)
    save_df = metrics_df.copy().astype(str)
    save_df = pd.concat([save_df, pd.DataFrame([summary])], ignore_index=True)
    save_df.to_csv(OUT_METRICS_CSV, index=False)
    print(f"[OK] Metrics saved to: {OUT_METRICS_CSV}")


def _save_plot(importance_df, r2_scores, mae_scores):
    top_n   = min(15, len(importance_df))
    top_mdi = importance_df.head(top_n).copy()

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
