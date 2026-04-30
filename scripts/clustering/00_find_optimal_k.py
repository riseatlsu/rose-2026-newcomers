import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pathlib import Path
from sklearn.metrics import silhouette_score
from sktime.clustering.k_means import TimeSeriesKMeans
from sktime.datatypes import convert

# Uses TimeSeriesKMeans with Euclidean distance for speed across the k sweep.
# DTW is too slow to sweep k=2..10 on 405 repos — use 01_timeseries_clustering.py
# for the final DTW-based clustering once k is chosen.

ROOT = Path(__file__).resolve().parents[2]
INFLOW_CSV = ROOT / "scripts" / "tables" / "inflow.csv"
FIG_DIR = ROOT / "figs" / "clustering"
FIG_DIR.mkdir(parents=True, exist_ok=True)

inflow = pd.read_csv(INFLOW_CSV)
week_cols = [c for c in inflow.columns if c != "project"]
X_raw = inflow[week_cols].values.astype(float)
X = convert(X_raw[:, np.newaxis, :], from_type="numpy3D", to_type="nested_univ")

K_RANGE = range(2, 11)
inertias = []
silhouette_scores = []

for k in K_RANGE:
    print(f"Fitting k={k}...")
    km = TimeSeriesKMeans(n_clusters=k, init_algorithm="kmeans++", metric="euclidean", random_state=42)
    km.fit(X)
    inertias.append(km.inertia_)
    silhouette_scores.append(silhouette_score(X_raw, km.labels_))

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))

ax1.plot(list(K_RANGE), inertias, marker="o")
ax1.set_xlabel("Number of clusters (k)")
ax1.set_ylabel("Inertia")
ax1.set_title("Elbow Method")
ax1.set_xticks(list(K_RANGE))

ax2.plot(list(K_RANGE), silhouette_scores, marker="o", color="orange")
ax2.set_xlabel("Number of clusters (k)")
ax2.set_ylabel("Silhouette Score")
ax2.set_title("Silhouette Method")
ax2.set_xticks(list(K_RANGE))

plt.suptitle("Optimal k for Newcomer Inflow Clustering (TimeSeriesKMeans, Euclidean)")
plt.tight_layout()
plt.savefig(FIG_DIR / "optimal_k.png", dpi=150)
plt.show()
