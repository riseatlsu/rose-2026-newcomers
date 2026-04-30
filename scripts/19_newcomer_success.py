#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script 19: Classify newcomers by whether they ever get a PR merged.

For every newcomer (first-time contributor to a repo) we look at ALL of
their pull requests in that same repo and record:

  - eventually_merged : at least one PR was merged
  - never_merged      : they submitted PRs but none were merged
  - no_prs            : no PR found for this newcomer in that repo

Input:  out/newcomer_first_contributions.csv  (newcomer list, window-based, output of script 12)
        out/filtered_repo_dataset.csv      (461-repo study set + metadata)
        scripts/data/ros_robotics_data/*/pull_requests.json
Output: out/newcomer_success.csv
"""

__author__ = "Elijah Phifer"
__contact__ = "elijah.phifer@lsu.edu"

import json
import os

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_ROOT = os.path.join(ROOT, "scripts", "data", "ros_robotics_data")
COMMITS_CSV = os.path.join(ROOT, "out", "newcomer_first_contributions.csv")
FILTERED_CSV = os.path.join(ROOT, "out", "filtered_repo_dataset.csv")
OUTPUT_CSV = os.path.join(ROOT, "out", "newcomer_success.csv")


def get_repo_dir(full_name):
    owner, repo = full_name.split("/", 1)
    d = os.path.join(DATA_ROOT, f"{owner}__{repo}")
    if os.path.exists(d):
        return d
    target = f"{owner}__{repo}".lower()
    for name in os.listdir(DATA_ROOT):
        if name.lower() == target:
            return os.path.join(DATA_ROOT, name)
    return None


def load_prs(repo_dir):
    path = os.path.join(repo_dir, "pull_requests.json")
    if not os.path.exists(path):
        return []
    with open(path) as f:
        obj = json.load(f)
    if isinstance(obj, dict):
        return obj.get("data", [])
    return obj if isinstance(obj, list) else []


def main():
    print("Loading filtered repo metadata...")
    repo_meta = pd.read_csv(
        FILTERED_CSV,
        usecols=["full_name", "Number of stars", "Repository age (months)", "Owner", "owner_type"],
    )
    repo_meta.rename(columns={
        "Number of stars": "stars",
        "Repository age (months)": "age_months",
        "Owner": "org",
    }, inplace=True)
    valid_repos = set(repo_meta["full_name"].dropna())
    print(f"  {len(valid_repos)} repos in study set")

    print("\nLoading newcomer list...")
    newcomers = pd.read_csv(
        COMMITS_CSV,
        dtype={"full_name": str, "author": str},
        usecols=["full_name", "author"],
        low_memory=False,
    )
    newcomers = newcomers[newcomers["full_name"].isin(valid_repos)].drop_duplicates()
    print(f"  {len(newcomers):,} newcomer-repo pairs")

    # Group newcomers by repo for efficient lookup
    repo_to_newcomers = newcomers.groupby("full_name")["author"].apply(set).to_dict()

    records = []
    for full_name, newcomer_set in repo_to_newcomers.items():
        repo_dir = get_repo_dir(full_name)
        if repo_dir is None:
            for author in newcomer_set:
                records.append({"full_name": full_name, "author": author, "outcome": "no_prs"})
            continue

        prs = load_prs(repo_dir)

        # Map user -> set of merged statuses across all their PRs
        user_merged: dict[str, bool] = {}
        user_has_pr: dict[str, bool] = {}
        for pr in prs:
            user = pr.get("user", "")
            if not user or user not in newcomer_set:
                continue
            merged_at = pr.get("merged_at")
            was_merged = merged_at is not None and merged_at not in ("", "None", None)
            user_has_pr[user] = True
            if was_merged:
                user_merged[user] = True
            elif user not in user_merged:
                user_merged[user] = False

        for author in newcomer_set:
            if author not in user_has_pr:
                outcome = "no_prs"
            elif user_merged.get(author, False):
                outcome = "eventually_merged"
            else:
                outcome = "never_merged"
            records.append({"full_name": full_name, "author": author, "outcome": outcome})

    out_df = pd.DataFrame(records)

    # Join repo metadata
    out_df = out_df.merge(repo_meta, on="full_name", how="left")

    # Stars bucket
    def stars_bucket(s):
        if pd.isna(s):
            return "unknown"
        s = int(s)
        if s < 10:   return "0-9"
        if s < 50:   return "10-49"
        if s < 200:  return "50-199"
        return "200+"

    # Age bucket
    def age_bucket(a):
        if pd.isna(a):
            return "unknown"
        a = float(a)
        if a < 24:   return "<2 yr"
        if a < 60:   return "2-5 yr"
        if a < 120:  return "5-10 yr"
        return "10+ yr"

    out_df["stars_bucket"] = out_df["stars"].apply(stars_bucket)
    out_df["age_bucket"] = out_df["age_months"].apply(age_bucket)

    out_df.to_csv(OUTPUT_CSV, index=False)

    print(f"\nOutcome summary:")
    print(out_df["outcome"].value_counts().to_string())
    print(f"\nSaved {len(out_df):,} rows to {OUTPUT_CSV}")


if __name__ == "__main__":
    main()
