#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script 13: Extract newcomer PR outcomes (merged vs. closed).

For each newcomer (identified from first_commits_by_author.json), this
script finds their first pull request to the same repo and records
whether it was merged or just closed without merge.

Approach:
  1. Build a mapping: (full_name, author_login) -> first-commit sha/details
     from newcomer_first_contributions.csv (output of script 12, window-based newcomers)
  2. For each repo, load pull_requests.json and find each user's first PR
  3. Join newcomers to their first PR by matching author_login == PR user
  4. Additions/deletions/file_extensions come from newcomer_first_contributions.csv
     because the per-repo PR JSON does not store those stats.

Output: out/newcomer_pr_outcomes.csv
Columns: full_name, author, sha, additions, deletions, file_extensions,
         pr_number, pr_state, pr_merged, pr_created_at, pr_merged_at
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
OUTPUT_CSV = os.path.join(ROOT, "out", "newcomer_pr_outcomes.csv")


def get_repo_dir(full_name):
    owner, repo = full_name.split("/", 1)
    # Direct match first
    d = os.path.join(DATA_ROOT, f"{owner}__{repo}")
    if os.path.exists(d):
        return d
    # Case-insensitive fallback
    target = f"{owner}__{repo}".lower()
    for name in os.listdir(DATA_ROOT):
        if name.lower() == target:
            return os.path.join(DATA_ROOT, name)
    return None


def load_json_data(path):
    if not os.path.exists(path):
        return []
    with open(path) as f:
        obj = json.load(f)
    if isinstance(obj, dict):
        return obj.get("data", [])
    return obj if isinstance(obj, list) else []


def main():
    # Load filtered repos
    print("Loading filtered repo list...")
    repo_meta = pd.read_csv(FILTERED_CSV, usecols=["full_name", "owner_type", "distros_present"])
    valid_repos = repo_meta["full_name"].dropna().tolist()
    print(f"  {len(valid_repos)} repos")

    # Load newcomer first-contribution spreadsheet
    print("\nLoading newcomer first-contribution spreadsheet...")
    first_contribs = pd.read_csv(
        COMMITS_CSV,
        dtype={"full_name": str, "author": str, "sha": str,
               "file_extensions": str, "commit_type": str},
        low_memory=False,
    )
    first_contribs = first_contribs[first_contribs["full_name"].isin(set(valid_repos))].copy()
    first_contribs["additions"] = pd.to_numeric(first_contribs["additions"], errors="coerce").fillna(0).astype(int)
    first_contribs["deletions"] = pd.to_numeric(first_contribs["deletions"], errors="coerce").fillna(0).astype(int)
    print(f"  {len(first_contribs):,} newcomer first contributions")

    # Build (full_name, author_login) -> commit row lookup
    contrib_lookup = first_contribs.set_index(["full_name", "author"])

    records = []
    no_pr_dir = 0
    no_pr_data = 0
    matched = 0

    print("\nMatching newcomers to their first PRs...")
    for full_name in valid_repos:
        repo_dir = get_repo_dir(full_name)
        if repo_dir is None:
            continue

        pr_path = os.path.join(repo_dir, "pull_requests.json")
        prs = load_json_data(pr_path)
        if not prs:
            no_pr_data += 1
            continue

        # Build: user -> list of (created_at, pr_record)
        user_prs: dict[str, list] = {}
        for pr in prs:
            user = pr.get("user", "")
            if not user:
                continue
            created = pr.get("created_at", "")
            user_prs.setdefault(user, []).append((created, pr))

        # For each PR user, pick their first PR by created_at
        for user, pr_list in user_prs.items():
            # Sort ascending by created_at to find first PR
            pr_list.sort(key=lambda x: x[0])
            first_pr = pr_list[0][1]

            # Check if this user is a newcomer in our dataset
            key = (full_name, user)
            if key not in contrib_lookup.index:
                continue  # Not in newcomer list (may have been excluded)

            row = contrib_lookup.loc[key]
            # If multiple rows (shouldn't happen), take first
            if isinstance(row, pd.DataFrame):
                row = row.iloc[0]

            pr_state = first_pr.get("state", "")
            merged_at = first_pr.get("merged_at", None)
            pr_merged = merged_at is not None and merged_at != "" and merged_at != "None"

            records.append({
                "full_name": full_name,
                "author": user,
                "sha": row.get("sha", ""),
                "additions": row.get("additions", 0),
                "deletions": row.get("deletions", 0),
                "files_changed": row.get("files_changed", 0),
                "file_extensions": row.get("file_extensions", ""),
                "commit_type": row.get("commit_type", ""),
                "pr_number": first_pr.get("number", ""),
                "pr_state": pr_state,
                "pr_merged": pr_merged,
                "pr_created_at": first_pr.get("created_at", ""),
                "pr_merged_at": merged_at,
            })
            matched += 1

    print(f"  Repos with no PR data: {no_pr_data}")
    print(f"  Newcomer-PR matches: {matched}")

    out_df = pd.DataFrame(records)

    # Parse file extensions
    def parse_extensions(val):
        if pd.isna(val) or str(val).strip().lower() in ("none", "", "nan"):
            return []
        return [e.strip().lower() for e in str(val).split("|") if e.strip() and e.strip().lower() != "none"]

    out_df["ext_list"] = out_df["file_extensions"].apply(parse_extensions)

    # Merge/closed summary
    n_merged = out_df["pr_merged"].sum()
    n_closed = (~out_df["pr_merged"]).sum()
    print(f"\n  Merged PRs:       {n_merged}")
    print(f"  Closed (unmerged): {n_closed}")
    print(f"  Total:            {len(out_df)}")

    out_df.to_csv(OUTPUT_CSV, index=False)
    print(f"\nSaved {len(out_df):,} rows to {OUTPUT_CSV}")


if __name__ == "__main__":
    main()
