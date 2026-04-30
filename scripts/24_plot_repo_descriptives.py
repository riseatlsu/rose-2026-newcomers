#!/usr/bin/env python3
"""
Script 24: Box-and-whisker plots from filtered_repo_dataset.csv.

Plots:
  1. Size of CONTRIBUTING (KB) by owner_type
  2. Size of CONTRIBUTING (KB) by distros_present
  3. Average time to close a pull request (days) by owner_type
  4. Average time to close an issue (days) by owner_type

Output: figs/descriptive/
"""

import os
import numpy as np
import matplotlib.pyplot as plt
import matplotlib as mpl
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV  = os.path.join(ROOT, "out", "filtered_repo_dataset.csv")
FIGS = os.path.join(ROOT, "figs", "descriptive")
os.makedirs(FIGS, exist_ok=True)

df = pd.read_csv(CSV)

# ── Palette ────────────────────────────────────────────────────────────────────
PALETTE = ["#4C72B0", "#DD8452", "#55A868", "#C44E52"]   # blue, orange, green, red

mpl.rcParams.update({
    "font.size":        12,
    "axes.titlesize":   13,
    "axes.labelsize":   12,
    "xtick.labelsize":  11,
    "ytick.labelsize":  11,
    "axes.linewidth":   1.4,
    "xtick.major.width": 1.4,
    "ytick.major.width": 1.4,
})

DISTRO_ORDER = ["Humble only", "Jazzy only", "Kilted only", "Multi-distro"]

def distro_group(val):
    if pd.isna(val):
        return None
    return val.capitalize() + " only" if "|" not in val else "Multi-distro"


def boxplot(ax, groups, values, title, ylabel):
    bp = ax.boxplot(
        values,
        tick_labels=groups,
        patch_artist=True,
        widths=0.5,
        flierprops=dict(marker="o", markerfacecolor="none", markersize=5,
                        linestyle="none", alpha=0.6, markeredgewidth=1.2),
        whiskerprops=dict(linewidth=2.0),
        capprops=dict(linewidth=2.0),
        boxprops=dict(linewidth=2.0),
        medianprops=dict(linewidth=2.5, color="white"),
    )
    for patch, color in zip(bp["boxes"], PALETTE):
        patch.set_facecolor(color)
        patch.set_alpha(0.85)
    for flier, color in zip(bp["fliers"], PALETTE):
        flier.set_markeredgecolor(color)

    ax.set_title(title, pad=10)
    ax.set_ylabel(ylabel)
    ax.yaxis.grid(True, linestyle="--", linewidth=0.8, alpha=0.6)
    ax.set_axisbelow(True)

    all_vals = pd.concat(values).dropna()
    if len(all_vals):
        ax.set_ylim(bottom=0, top=np.percentile(all_vals, 99) * 1.15)


# ── 1. CONTRIBUTING size by owner_type ────────────────────────────────────────
col = "Size of CONTRIBUTING (KB)"
sub = df[df["has_contributing"] == True][[col, "owner_type"]].dropna()

groups = sorted(sub["owner_type"].unique())
values = [sub.loc[sub["owner_type"] == g, col] for g in groups]

fig, ax = plt.subplots(figsize=(6, 5))
boxplot(ax, groups, values,
        title="Size of CONTRIBUTING File by Owner Type",
        ylabel="Size (KB)")
plt.tight_layout()
fig.savefig(os.path.join(FIGS, "contributing_size_by_owner_type.png"), dpi=150)
plt.close()

# ── 2. CONTRIBUTING size by distros_present ───────────────────────────────────
sub = df[df["has_contributing"] == True][[col, "distros_present"]].copy()
sub["distro_group"] = sub["distros_present"].apply(distro_group)
sub = sub.dropna(subset=[col, "distro_group"])

groups = [g for g in DISTRO_ORDER if g in sub["distro_group"].values]
values = [sub.loc[sub["distro_group"] == g, col] for g in groups]
counts = [len(v) for v in values]

fig, ax = plt.subplots(figsize=(7, 5))
boxplot(ax, [f"{g}\n(n={n})" for g, n in zip(groups, counts)], values,
        title="Size of CONTRIBUTING File by ROS Distribution",
        ylabel="Size (KB)")
plt.tight_layout()
fig.savefig(os.path.join(FIGS, "contributing_size_by_distro.png"), dpi=150)
plt.close()

# ── 3. Avg time to close a PR by owner_type ───────────────────────────────────
col = "Average time to close a pull request (days)"
sub = df[[col, "owner_type"]].dropna()

groups = sorted(sub["owner_type"].unique())
values = [sub.loc[sub["owner_type"] == g, col] for g in groups]

fig, ax = plt.subplots(figsize=(6, 5))
boxplot(ax, groups, values,
        title="Average Time to Close a Pull Request by Owner Type",
        ylabel="Days")
plt.tight_layout()
fig.savefig(os.path.join(FIGS, "pr_close_time_by_owner_type.png"), dpi=150)
plt.close()

# ── 4. Avg time to close an issue by owner_type ───────────────────────────────
col = "Average time to close an issue (days)"
sub = df[[col, "owner_type"]].dropna()

groups = sorted(sub["owner_type"].unique())
values = [sub.loc[sub["owner_type"] == g, col] for g in groups]

fig, ax = plt.subplots(figsize=(6, 5))
boxplot(ax, groups, values,
        title="Average Time to Close an Issue by Owner Type",
        ylabel="Days")
plt.tight_layout()
fig.savefig(os.path.join(FIGS, "issue_close_time_by_owner_type.png"), dpi=150)
plt.close()

print("Saved 4 plots to", FIGS)
