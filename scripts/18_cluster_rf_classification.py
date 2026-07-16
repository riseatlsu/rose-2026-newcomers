#!/usr/bin/env python3
# -*- coding: utf-8 -*-

__author__  = "Elijah Phifer"
__contact__ = "elijah.phifer@lsu.edu"

"""
Random Forest classification to identify which features predict the time
series cluster a repository belongs to (clusters produced by script 17).

Inputs:
  out/ts_cluster_assignments.csv     — project → cluster label (from script 17)
  out/filtered_repo_dataset.csv      — per-repo features
  scripts/tables/rf_features.json   — feature definitions (shared with script 16)

Outputs:
  out/cluster_rf_feature_importances.csv   — MDI + permutation importances, ranked
  out/cluster_rf_metrics.csv               — per-fold and summary precision/recall/F1/accuracy
"""

import os
import json
import numpy as np
import pandas as pd

from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import cross_validate, cross_val_predict, StratifiedKFold
from sklearn.inspection import permutation_importance
from sklearn.metrics import (precision_score, recall_score, f1_score,
                             accuracy_score, classification_report)
from sklearn.preprocessing import LabelEncoder

# ─── paths ────────────────────────────────────────────────────────────────────
SCRIPT_DIR        = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT         = os.path.join(SCRIPT_DIR, "..")
CLUSTERS_CSV      = os.path.join(REPO_ROOT, "out", "ts_cluster_assignments.csv")
FEATURES_CSV      = os.path.join(REPO_ROOT, "out", "filtered_repo_dataset.csv")
RF_FEATURES_JSON  = os.path.join(SCRIPT_DIR, "tables", "rf_features.json")
OUT_IMPORTANCE    = os.path.join(REPO_ROOT, "out", "cluster_rf_feature_importances.csv")
OUT_METRICS       = os.path.join(REPO_ROOT, "out", "cluster_rf_metrics.csv")


# ─── helpers ──────────────────────────────────────────────────────────────────
def load_rf_features() -> tuple[list[str], dict[str, str]]:
    with open(RF_FEATURES_JSON, "r", encoding="utf-8") as f:
        entries = json.load(f)
    cols   = [e["col"]   for e in entries]
    labels = {e["col"]: e["label"] for e in entries}
    return cols, labels


def load_features(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, low_memory=False)
    df["project"] = df["Owner"].str.strip() + "/" + df["Name"].str.strip()
    df = df.set_index("project")

    df["num_stars"]       = pd.to_numeric(df["Number of stars"], errors="coerce")
    df["time_to_merge"]   = pd.to_numeric(df["Average time to merge a pull request (days)"], errors="coerce")
    df["age_months"]      = pd.to_numeric(df["Repository age (months)"], errors="coerce")
    df["num_forks"]       = pd.to_numeric(df["Number of forks"], errors="coerce")
    df["num_integrators"] = pd.to_numeric(df["integrators_count"], errors="coerce")

    df["num_languages"] = df["languages"].apply(
        lambda x: len([s for s in str(x).split(";") if s.strip()])
        if pd.notna(x) and str(x).strip() not in ("", "nan") else 0
    )

    df["_main_lang_raw"] = df["languages"].apply(
        lambda x: str(x).split(";")[0].strip()
        if pd.notna(x) and str(x).strip() not in ("", "nan") else "unknown"
    )
    le = LabelEncoder()
    df["main_language"] = le.fit_transform(df["_main_lang_raw"])

    for col in ["has_readme", "has_wiki", "has_contributing", "has_issue_template",
                "has_pr_template", "has_code_of_conduct", "has_newcomer_labels"]:
        if col in df.columns:
            df[col] = df[col].apply(
                lambda x: 1 if str(x).strip().lower() in ("true", "1", "yes") else 0
            )

    df["has_license"] = df["License"].apply(
        lambda x: 1 if pd.notna(x) and str(x).strip() not in ("", "nan", "None") else 0
    )

    df["owner_type_enc"] = df["owner_type"].apply(
        lambda x: 1 if str(x).strip() == "Organization" else 0
    )

    return df


def sig_stars(p: float) -> str:
    if p < 0.001: return "***"
    if p < 0.01:  return "**"
    if p < 0.05:  return "*"
    return "ns"


# ─── main ─────────────────────────────────────────────────────────────────────
def main():
    os.makedirs(os.path.join(REPO_ROOT, "out"), exist_ok=True)

    feature_cols, col_to_label = load_rf_features()

    clusters = pd.read_csv(CLUSTERS_CSV)
    clusters["project"] = clusters["project"].str.strip()
    clusters = clusters.set_index("project")

    feat_df = load_features(FEATURES_CSV)

    present = [c for c in feature_cols if c in feat_df.columns]
    missing = [c for c in feature_cols if c not in feat_df.columns]
    if missing:
        print(f"[WARN] Features not found (skipped): {missing}")

    joined = feat_df[present].join(clusters["cluster"], how="inner").dropna(subset=["cluster"])
    joined[present] = joined[present].apply(lambda col: col.fillna(col.median()))

    X = joined[present].values
    y = joined["cluster"].astype(int).values
    n_classes = len(np.unique(y))

    print(f"[INFO] Dataset: {len(joined)} repositories, {len(present)} features, {n_classes} clusters")
    print(f"[INFO] Cluster distribution: { {int(k): int(v) for k, v in zip(*np.unique(y, return_counts=True))} }")

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    rf = RandomForestClassifier(n_estimators=500, random_state=42, n_jobs=-1)

    # ── per-fold precision / recall / F1 / accuracy ───────────────────────────
    print(f"\n{'='*60}")
    print("CROSS-VALIDATED CLASSIFICATION METRICS  (5-fold stratified)")
    print(f"{'='*60}")

    fold_rows = []
    for fold_idx, (train_idx, test_idx) in enumerate(cv.split(X, y), start=1):
        X_tr, X_te = X[train_idx], X[test_idx]
        y_tr, y_te = y[train_idx], y[test_idx]
        rf.fit(X_tr, y_tr)
        y_pred = rf.predict(X_te)
        fold_rows.append({
            "Fold":      fold_idx,
            "Precision": precision_score(y_te, y_pred, average="weighted", zero_division=0),
            "Recall":    recall_score(y_te, y_pred, average="weighted", zero_division=0),
            "F1-Score":  f1_score(y_te, y_pred, average="weighted", zero_division=0),
            "Accuracy":  accuracy_score(y_te, y_pred),
        })

    metrics_df = pd.DataFrame(fold_rows)
    summary = {
        "Fold":      "Mean ± Std",
        "Precision": f"{metrics_df['Precision'].mean():.3f} ± {metrics_df['Precision'].std():.3f}",
        "Recall":    f"{metrics_df['Recall'].mean():.3f} ± {metrics_df['Recall'].std():.3f}",
        "F1-Score":  f"{metrics_df['F1-Score'].mean():.3f} ± {metrics_df['F1-Score'].std():.3f}",
        "Accuracy":  f"{metrics_df['Accuracy'].mean():.3f} ± {metrics_df['Accuracy'].std():.3f}",
    }

    header = f"  {'Fold':<12} {'Precision':>10} {'Recall':>10} {'F1-Score':>10} {'Accuracy':>10}"
    sep    = "  " + "-" * (len(header) - 2)
    print(header)
    print(sep)
    for _, r in metrics_df.iterrows():
        print(f"  {int(r['Fold']):<12} {r['Precision']:>10.3f} {r['Recall']:>10.3f} "
              f"{r['F1-Score']:>10.3f} {r['Accuracy']:>10.3f}")
    print(sep)
    print(f"  {summary['Fold']:<12} {summary['Precision']:>10} {summary['Recall']:>10} "
          f"{summary['F1-Score']:>10} {summary['Accuracy']:>10}")

    y_oof = cross_val_predict(rf, X, y, cv=cv)
    class_names = [f"Cluster {i}" for i in sorted(np.unique(y))]
    print(f"\nClassification Report (out-of-fold predictions):")
    print(classification_report(y, y_oof, target_names=class_names))

    save_df = metrics_df.copy().astype(str)
    save_df = pd.concat([save_df, pd.DataFrame([summary])], ignore_index=True)
    save_df.to_csv(OUT_METRICS, index=False)
    print(f"[OK] Metrics saved: {OUT_METRICS}")

    # ── MDI + permutation feature importances ─────────────────────────────────
    print(f"\n{'='*60}")
    print("FEATURE IMPORTANCES")
    print(f"{'='*60}")

    cv_results = cross_validate(rf, X, y, cv=cv, return_estimator=True)
    mdi_matrix = np.stack([est.feature_importances_ for est in cv_results["estimator"]])
    mdi_mean   = mdi_matrix.mean(axis=0)
    mdi_std    = mdi_matrix.std(axis=0)

    rf_full = RandomForestClassifier(n_estimators=500, random_state=42, n_jobs=-1)
    rf_full.fit(X, y)
    perm      = permutation_importance(rf_full, X, y, n_repeats=30, random_state=42, n_jobs=-1)
    perm_mean = perm.importances_mean
    perm_std  = perm.importances_std

    labels = [col_to_label.get(c, c) for c in present]
    importance_df = pd.DataFrame({
        "Feature":   labels,
        "col":       present,
        "MDI Mean":  mdi_mean,
        "MDI Std":   mdi_std,
        "Perm Mean": perm_mean,
        "Perm Std":  perm_std,
    }).sort_values("MDI Mean", ascending=False).reset_index(drop=True)

    importance_df["Rank"] = importance_df.index + 1

    print(f"\n  {'Rank':>4}  {'Feature':<36} {'MDI Mean':>10} {'Perm Mean':>10}")
    print(f"  " + "-" * 64)
    for _, row in importance_df.iterrows():
        print(f"  {int(row['Rank']):>4}  {row['Feature']:<36} "
              f"{row['MDI Mean']:>10.4f} {row['Perm Mean']:>10.4f}")

    importance_df[["Rank", "Feature", "col", "MDI Mean", "MDI Std", "Perm Mean", "Perm Std"]].to_csv(
        OUT_IMPORTANCE, index=False
    )
    print(f"\n[OK] Importances saved: {OUT_IMPORTANCE}")


if __name__ == "__main__":
    main()
