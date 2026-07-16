#!/usr/bin/env python3
# -*- coding: utf-8 -*-

__author__  = "Elijah Phifer"
__contact__ = "elijah.phifer@lsu.edu"

"""
Time series clustering of per-repository newcomer inflow using sktime's
TimeSeriesKMeans with DTW distance.

An elbow + silhouette diagnostic plot is saved first so you can pick K,
then the final clustering runs with N_CLUSTERS and produces a cluster plot
and per-cluster project counts.

Inputs:
  scripts/tables/inflow.csv   — weekly newcomer counts per repo

Outputs:
  figs/ts_cluster_diagnostic.png/.eps   — elbow + silhouette (choose K here)
  figs/ts_cluster_plot.png/.eps         — per-cluster time series plot
  out/ts_cluster_assignments.csv        — project → cluster label
"""

import os
import re
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from sklearn.model_selection import train_test_split
from sklearn.metrics import silhouette_score
from sktime.clustering.k_means import TimeSeriesKMeans
from sktime.clustering.utils.plotting._plot_partitions import plot_cluster_algorithm

# ─── configuration ────────────────────────────────────────────────────────────
N_CLUSTERS = 3          # ← change this after inspecting the diagnostic plot
K_RANGE    = range(2, 4)

# ─── paths ────────────────────────────────────────────────────────────────────
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT  = os.path.join(SCRIPT_DIR, "..")
INFLOW_CSV = os.path.join(SCRIPT_DIR, "tables", "inflow.csv")
FIGS_DIR   = os.path.join(REPO_ROOT, "figs")
OUT_CSV    = os.path.join(REPO_ROOT, "out", "ts_cluster_assignments.csv")


def load_panel(path: str) -> tuple[np.ndarray, list[str]]:
    """Load inflow.csv and return a 3-D numpy array (n, 1, t) for sktime."""
    df = pd.read_csv(path)
    week_cols = [c for c in df.columns if re.match(r"^\(\d+,\s*\d+\)$", c.strip())]
    projects  = df["project"].tolist()
    X = df[week_cols].apply(pd.to_numeric, errors="coerce").fillna(0).values
    # sktime panel shape: (n_instances, n_columns, n_timepoints)
    return X[:, np.newaxis, :].astype(float), projects


def fit_kmeans(X: np.ndarray, k: int) -> TimeSeriesKMeans:
    km = TimeSeriesKMeans(
        n_clusters=k,
        init_algorithm="kmeans++",
        metric="dtw",
        random_state=42,
    )
    km.fit(X)
    return km


def save_diagnostic(X: np.ndarray):
    """Compute and save the elbow + silhouette diagnostic plot."""
    print(f"[INFO] Computing elbow/silhouette for k = {list(K_RANGE)} ...")
    X_2d = X[:, 0, :]   # (n, t) for silhouette_score

    inertias    = []
    sil_scores  = []

    for k in K_RANGE:
        print(f"  k={k} ...", end=" ", flush=True)
        km     = fit_kmeans(X, k)
        labels = km.predict(X)
        inertias.append(km.inertia_)
        sil = silhouette_score(X_2d, labels, metric="euclidean")
        sil_scores.append(sil)
        print(f"inertia={km.inertia_:.1f}  silhouette={sil:.3f}")

    ks = list(K_RANGE)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 4))

    ax1.plot(ks, inertias, marker="o", color="#4E79A7", linewidth=2)
    ax1.set_xlabel("Number of clusters (k)", fontsize=11)
    ax1.set_ylabel("Inertia", fontsize=11)
    ax1.set_title("Elbow Plot", fontsize=12, fontweight="bold")
    ax1.set_xticks(ks)
    ax1.grid(True, color="#d9d9d9", linewidth=0.5)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    ax2.plot(ks, sil_scores, marker="o", color="#F28E2B", linewidth=2)
    ax2.set_xlabel("Number of clusters (k)", fontsize=11)
    ax2.set_ylabel("Silhouette Score", fontsize=11)
    ax2.set_title("Silhouette Plot", fontsize=12, fontweight="bold")
    ax2.set_xticks(ks)
    ax2.grid(True, color="#d9d9d9", linewidth=0.5)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    plt.tight_layout()

    png_path = os.path.join(FIGS_DIR, "ts_cluster_diagnostic.png")
    eps_path = os.path.join(FIGS_DIR, "ts_cluster_diagnostic.eps")
    fig.savefig(png_path, dpi=150, bbox_inches="tight")
    fig.savefig(eps_path, format="eps", bbox_inches="tight")
    plt.close(fig)
    print(f"[OK] Diagnostic plot saved: {png_path}")
    print(f"[OK] Diagnostic plot saved: {eps_path}")


def save_cluster_plot(km: TimeSeriesKMeans, X_test: np.ndarray):
    plot_cluster_algorithm(km, X_test, km.n_clusters)
    fig = plt.gcf()
    fig.suptitle(
        f"TimeSeriesKMeans (k={N_CLUSTERS}, DTW) — newcomer inflow per repo",
        fontsize=10, y=1.01,
    )
    plt.tight_layout()

    png_path = os.path.join(FIGS_DIR, "ts_cluster_plot.png")
    eps_path = os.path.join(FIGS_DIR, "ts_cluster_plot.eps")
    fig.savefig(png_path, dpi=150, bbox_inches="tight")
    fig.savefig(eps_path, format="eps", bbox_inches="tight")
    plt.close(fig)
    print(f"[OK] Cluster plot saved: {png_path}")
    print(f"[OK] Cluster plot saved: {eps_path}")


def main():
    os.makedirs(FIGS_DIR, exist_ok=True)
    os.makedirs(os.path.join(REPO_ROOT, "out"), exist_ok=True)

    X, projects = load_panel(INFLOW_CSV)
    print(f"[INFO] Panel shape: {X.shape}  (repos × dims × weeks)")

    # ── diagnostic: elbow + silhouette ───────────────────────────────────────
    save_diagnostic(X)

    # ── final clustering with chosen N_CLUSTERS ───────────────────────────────
    print(f"\n[INFO] Running final clustering with k={N_CLUSTERS} ...")
    X_train, X_test = train_test_split(X, test_size=0.25, random_state=42)

    km = fit_kmeans(X_train, N_CLUSTERS)
    save_cluster_plot(km, X_test)

    # ── assignments + cluster sizes ───────────────────────────────────────────
    all_labels  = km.predict(X)
    assignments = pd.DataFrame({"project": projects, "cluster": all_labels})
    assignments.to_csv(OUT_CSV, index=False)
    print(f"[OK] Assignments saved: {OUT_CSV}")

    counts = assignments["cluster"].value_counts().sort_index()
    print(f"\nProjects per cluster (k={N_CLUSTERS}):")
    print(f"  {'Cluster':>8}  {'# Projects':>10}")
    print(f"  {'-'*20}")
    for cluster_id, count in counts.items():
        print(f"  {cluster_id:>8}  {count:>10}")
    print(f"  {'-'*20}")
    print(f"  {'Total':>8}  {counts.sum():>10}")


if __name__ == "__main__":
    main()
