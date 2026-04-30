import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pathlib import Path
from sklearn.model_selection import train_test_split
from sktime.clustering.k_means import TimeSeriesKMeans
from sktime.clustering.utils.plotting._plot_partitions import (
    _get_cluster_values,
    _plot,
)
from sktime.datatypes import convert, convert_to

ROOT = Path(__file__).resolve().parents[2]
INFLOW_CSV = ROOT / "scripts" / "tables" / "inflow.csv"
FIG_DIR = ROOT / "figs" / "clustering"
OUT_DIR = ROOT / "out" / "clustering"
FIG_DIR.mkdir(parents=True, exist_ok=True)
OUT_DIR.mkdir(parents=True, exist_ok=True)

inflow = pd.read_csv(INFLOW_CSV)
week_cols = [c for c in inflow.columns if c != "project"]
X_raw = inflow[week_cols].values.astype(float)

# convert to sktime nested DataFrame (n_instances, 1, n_timepoints)
X = convert(X_raw[:, np.newaxis, :], from_type="numpy3D", to_type="nested_univ")
y = inflow["project"].values

X_train, X_test, y_train, y_test = train_test_split(X, y, random_state=42)

k_means = TimeSeriesKMeans(n_clusters=2, init_algorithm="kmeans++", metric="euclidean")
k_means.fit(X_train)
k = k_means.n_clusters
predict_series = convert_to(X_test, "numpy3D")
indexes = k_means.predict(predict_series)
centers = k_means.cluster_centers_
series_values = _get_cluster_values(indexes, predict_series, k)

with open(OUT_DIR / "cluster_counts.txt", "w") as f:
    f.write(f"k = {k}  |  test set (n={len(indexes)})\n")
    f.write("-" * 30 + "\n")
    for i in range(k):
        count = (indexes == i).sum()
        f.write(f"Cluster {i}: {count} repos\n")

fig, axes = plt.subplots(nrows=k, ncols=1, figsize=(5, 10))
for i in range(k):
    _plot(series_values[i], centers[i], axes[i])
    axes[i].set_title(f"Cluster {i}")

# Shared y-axis scale so clusters are visually comparable
y_min = min(ax.get_ylim()[0] for ax in axes)
y_max = max(ax.get_ylim()[1] for ax in axes)
for ax in axes:
    ax.set_ylim(y_min, y_max)

plt.tight_layout()
fig.savefig(FIG_DIR / "cluster_partitions.png", dpi=150)
plt.show()
