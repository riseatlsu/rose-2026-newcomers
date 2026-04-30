#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script 12: Prepare newcomer first-contribution details.

Newcomers are identified using the same method as 15_inflow.py:
  - Read commits.json for each repo
  - Find each author's earliest commit date across ALL repo history
  - A newcomer is an author whose first-ever commit to this repo falls
    within the 52-week window (WINDOW_START to WINDOW_END)
  - Look up commit details (additions, deletions, file_extensions,
    commit_type) from first_commits_by_author.json by author_login

Input:  scripts/data/ros_robotics_data/*/commits.json
        scripts/data/ros_robotics_data/*/first_commits_by_author.json
        out/filtered_repo_dataset.csv
Output: out/newcomer_first_contributions.csv
"""

__author__ = "Elijah Phifer"
__contact__ = "elijah.phifer@lsu.edu"

import json
import os
from datetime import datetime, timedelta

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_ROOT = os.path.join(ROOT, "scripts", "data", "ros_robotics_data")
FILTERED_CSV = os.path.join(ROOT, "out", "filtered_repo_dataset.csv")
OUTPUT_CSV = os.path.join(ROOT, "out", "newcomer_first_contributions.csv")

# 52-week window — identical to 12_inflow.py
WINDOW_END = datetime(2026, 4, 25).date()
WINDOW_START = WINDOW_END - timedelta(weeks=51)


# Repos renamed/transferred on GitHub after data collection.
# Maps current full_name (from filtered_repo_dataset.csv) -> old data-dir name.
_REPO_ALIASES = {
    "realsenseai/realsense-ros":                    "IntelRealSense__realsense-ros",
    "realsenseai/librealsense":                     "IntelRealSense__librealsense",
    "moveit/moveit2":                               "ros-planning__moveit2",
    "ros-navigation/navigation2":                   "ros-planning__navigation2",
    "moveit/geometric_shapes":                      "ros-planning__geometric_shapes",
    "moveit/moveit_visual_tools":                   "ros-planning__moveit_visual_tools",
    "moveit/srdfdom":                               "ros-planning__srdfdom",
    "moveit/warehouse_ros_sqlite":                  "ros-planning__warehouse_ros_sqlite",
    "frankarobotics/franka_ros2":                   "frankaemika__franka_ros2",
    "frankarobotics/franka_description":            "frankaemika__franka_description",
    "frankarobotics/libfranka":                     "frankaemika__libfranka",
    "OctoMap/octomap":                              "octomap__octomap",
    "TonyWelte/rosidlcpp":                          "Tonywelte__rosidlcpp",
    "autowarefoundation/callback_isolated_executor": "tier4__callback_isolated_executor",
    "fzi-forschungszentrum-informatik/Lanelet2":    "fzi-forschungszentrum-informatik__lanelet2",
    "Fields2Cover/Fields2Cover":                    "Fields2Cover__fields2cover",
    "enactic/openarm_ros2":                         "reazon-research__openarm_ros2",
    "FlexBE/flexbe_behavior_engine":                "flexbe__flexbe_behavior_engine",
    # Actual repo renames
    "LOEWE-emergenCITY/ros_babel_fish":             "LOEWE-emergenCITY__ros2_babel_fish",
    "SBG-Systems/sbg_ros2_driver":                  "SBG-Systems__sbg_ros2",
    "automatika-robotics/embodied-agents":          "automatika-robotics__ros-agents",
    "automatika-robotics/sugarcoat":                "automatika-robotics__ros-sugar",
    "boschglobal/rokit_ros_bridge":                 "boschglobal__locator_ros_bridge",
}


def get_repo_dir(full_name):
    # 1. Exact match
    owner, repo = full_name.split("/", 1)
    d = os.path.join(DATA_ROOT, f"{owner}__{repo}")
    if os.path.exists(d):
        return d

    # 2. Case-insensitive exact match
    target = f"{owner}__{repo}".lower()
    for name in os.listdir(DATA_ROOT):
        if name.lower() == target:
            return os.path.join(DATA_ROOT, name)

    # 3. Alias map for renamed/transferred repos
    alias = _REPO_ALIASES.get(full_name)
    if alias:
        d = os.path.join(DATA_ROOT, alias)
        if os.path.exists(d):
            return d

    return None


def load_json_data(path):
    if not os.path.exists(path):
        return []
    with open(path) as f:
        obj = json.load(f)
    if isinstance(obj, dict):
        return obj.get("data", [])
    return obj if isinstance(obj, list) else []


def parse_file_extensions(files):
    """Extract pipe-separated file extensions from a list of file dicts."""
    if not files:
        return ""
    exts = set()
    for f in files:
        filename = f.get("filename", "") if isinstance(f, dict) else str(f)
        _, ext = os.path.splitext(filename)
        if ext:
            exts.add(ext.lstrip(".").lower())
    return "|".join(sorted(exts)) if exts else ""


def get_window_newcomers(repo_dir, full_name):
    """
    Identify newcomers: contributors whose first-ever commit to this repo
    falls within the 52-week window (WINDOW_START to WINDOW_END).

      1. Read ALL commits.json and find each author's earliest commit date
         across the full repo history.
      2. A newcomer is an author whose earliest commit date >= WINDOW_START.
      3. Look up commit details from first_commits_by_author.json by login.

    Returns a list of row dicts, one per newcomer.
    """
    commits = load_json_data(os.path.join(repo_dir, "commits.json"))

    # Build per-author first commit date and login across ALL repo history
    author_first_date = {}   # display_name -> earliest commit date
    author_login_map = {}    # display_name -> login

    for commit in commits:
        author_display = commit.get("author", "")
        author_login = commit.get("author_login") or author_display
        date_str = commit.get("date") or commit.get("author_date", "")
        if not author_display or not date_str:
            continue
        try:
            commit_date = datetime.strptime(date_str, "%Y-%m-%dT%H:%M:%SZ").date()
        except Exception:
            continue
        if author_display not in author_first_date or commit_date < author_first_date[author_display]:
            author_first_date[author_display] = commit_date
            author_login_map[author_display] = author_login

    # A newcomer is someone whose first-ever commit to this repo is within the window
    seen_display = []
    display_to_login = {}
    for author_display, first_date in author_first_date.items():
        if first_date >= WINDOW_START:
            seen_display.append(author_display)
            display_to_login[author_display] = author_login_map[author_display]

    if not seen_display:
        return []

    # Step 2: look up commit details from first_commits_by_author.json by login
    fca = load_json_data(os.path.join(repo_dir, "first_commits_by_author.json"))
    details_by_login = {c.get("author", ""): c for c in fca}

    rows = []
    for display_name in seen_display:
        login = display_to_login[display_name]
        detail = details_by_login.get(login, {})
        rows.append({
            "full_name": full_name,
            "author": login,            # login used for PR matching downstream
            "author_display": display_name,
            "sha": detail.get("sha", ""),
            "message": detail.get("message", ""),
            "additions": detail.get("additions", 0),
            "deletions": detail.get("deletions", 0),
            "files_changed": detail.get("files_changed", 0),
            "file_extensions": parse_file_extensions(detail.get("files", [])),
            "commit_type": detail.get("commit_type", ""),
        })

    return rows


def main():
    print(f"Window: {WINDOW_START} to {WINDOW_END} (same as 12_inflow.py, 52 weeks)")

    # Load filtered repo metadata
    print("\nLoading filtered repo metadata...")
    repo_meta = pd.read_csv(
        FILTERED_CSV,
        usecols=["full_name", "Number of stars", "Repository age (months)",
                 "Owner", "owner_type", "distros_present", "created_at"],
    )
    repo_meta.rename(columns={
        "Number of stars": "stars",
        "Repository age (months)": "age_months",
        "Owner": "org",
    }, inplace=True)
    valid_repos = repo_meta["full_name"].dropna().tolist()
    print(f"  {len(valid_repos)} repos in filtered dataset")

    # Collect window newcomers from each repo
    print("\nIdentifying window newcomers from commits.json...")
    all_rows = []
    no_dir = 0
    no_newcomers = 0

    for full_name in valid_repos:
        repo_dir = get_repo_dir(full_name)
        if repo_dir is None:
            no_dir += 1
            continue
        rows = get_window_newcomers(repo_dir, full_name)
        if not rows:
            no_newcomers += 1
        all_rows.extend(rows)

    print(f"  Repos with no data dir: {no_dir}")
    print(f"  Repos with no window newcomers: {no_newcomers}")
    print(f"  Total newcomer rows: {len(all_rows):,}")

    df = pd.DataFrame(all_rows)

    # Ensure numeric types
    df["additions"] = pd.to_numeric(df["additions"], errors="coerce").fillna(0).astype(int)
    df["deletions"] = pd.to_numeric(df["deletions"], errors="coerce").fillna(0).astype(int)
    df["files_changed"] = pd.to_numeric(df["files_changed"], errors="coerce").fillna(0).astype(int)

    # Join repo metadata
    df = df.merge(repo_meta, on="full_name", how="left")

    # Stars bucket
    def stars_bucket(s):
        if pd.isna(s):
            return "unknown"
        s = int(s)
        if s < 10:    return "0-9"
        elif s < 50:  return "10-49"
        elif s < 200: return "50-199"
        return "200+"

    # Age bucket
    def age_bucket(a):
        if pd.isna(a):
            return "unknown"
        a = float(a)
        if a < 24:    return "<2 yr"
        elif a < 60:  return "2-5 yr"
        elif a < 120: return "5-10 yr"
        return "10+ yr"

    df["stars_bucket"] = df["stars"].apply(stars_bucket)
    df["age_bucket"] = df["age_months"].apply(age_bucket)
    df["ext_list"] = df["file_extensions"].apply(
        lambda v: [e.strip().lower() for e in str(v).split("|")
                   if e.strip() and e.strip().lower() not in ("none", "", "nan")]
        if pd.notna(v) else []
    )

    df.to_csv(OUTPUT_CSV, index=False)
    print(f"\nSaved {len(df):,} rows to {OUTPUT_CSV}")
    print(f"\nColumn summary:")
    print(df[["full_name", "author", "additions", "deletions",
              "files_changed", "file_extensions", "commit_type",
              "stars_bucket", "age_bucket", "org"]].describe(include="all").to_string())


if __name__ == "__main__":
    main()
