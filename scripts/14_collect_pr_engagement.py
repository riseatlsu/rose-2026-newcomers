#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script 14: Collect PR engagement data for newcomer pull requests.

For every newcomer PR in newcomer_pr_outcomes.csv, fetches from GitHub:
  - Issue-thread comments  GET /repos/{owner}/{repo}/issues/{number}/comments
  - PR reviews             GET /repos/{owner}/{repo}/pulls/{number}/reviews

Computes per-PR:
  - n_comments          : issue-thread comments (non-bot, any author)
  - n_reviews           : review submissions (non-bot, non-PENDING)
  - n_interactions      : n_comments + n_reviews
  - first_response_at   : earliest non-author, non-bot comment or review
  - time_to_first_response_hours
  - time_to_close_hours : closed_at − created_at (NaN if PR is still open)

closed_at is read from the already-collected pull_requests.json to avoid
extra API calls.

Input:  out/newcomer_pr_outcomes.csv
        scripts/data/ros_robotics_data/*/pull_requests.json
Output: out/newcomer_pr_engagement.csv
"""

__author__ = "Elijah Phifer"
__contact__ = "elijah.phifer@lsu.edu"

import os
import time
import json

import pandas as pd
import requests
from dotenv import load_dotenv
from dateutil.parser import parse as parse_date

load_dotenv()

ROOT        = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_ROOT   = os.path.join(ROOT, "scripts", "data", "ros_robotics_data")
PR_OUTCOMES = os.path.join(ROOT, "out", "newcomer_pr_outcomes.csv")
OUTPUT_CSV  = os.path.join(ROOT, "out", "newcomer_pr_engagement.csv")

TOKEN = os.getenv("GITHUB_TOKEN")
if not TOKEN:
    raise ValueError("GITHUB_TOKEN not set in environment.")

HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}

_TRANSIENT    = {500, 502, 503, 504}
_MAX_RETRIES  = 5
_BACKOFF_BASE = 10


# ── GitHub REST with retry ────────────────────────────────────────────────────

def fetch_rest(url, params=None):
    for attempt in range(_MAX_RETRIES):
        try:
            r = requests.get(url, headers=HEADERS, params=params, timeout=30)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 429:
                wait = int(r.headers.get("Retry-After", 60))
                print(f"  [RATE-LIMIT] waiting {wait}s …")
                time.sleep(wait)
                continue
            if r.status_code in _TRANSIENT:
                wait = _BACKOFF_BASE * (2 ** attempt)
                print(f"  [RETRY] {r.status_code} — waiting {wait}s …")
                time.sleep(wait)
                continue
            if r.status_code == 404:
                return []      # PR/repo deleted or private
            if r.status_code == 410:
                return []      # Gone
            print(f"  [WARN] {r.status_code} for {url}")
            return []
        except requests.exceptions.RequestException as e:
            wait = _BACKOFF_BASE * (2 ** attempt)
            print(f"  [RETRY] Network error: {e} — waiting {wait}s …")
            time.sleep(wait)
    print(f"  [FAIL] Exhausted retries for {url}")
    return []


def fetch_all_pages(url):
    """Collect all pages of a paginated GitHub list endpoint."""
    items = []
    page = 1
    while True:
        batch = fetch_rest(url, params={"per_page": 100, "page": page})
        if not isinstance(batch, list) or not batch:
            break
        items.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return items


# ── Helpers ───────────────────────────────────────────────────────────────────

def is_bot(login: str) -> bool:
    return login.endswith("[bot]") or login.lower() in {"github-actions", "codecov"}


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


def load_pr_closed_at(full_name, pr_number):
    """Read closed_at from the already-collected pull_requests.json."""
    repo_dir = get_repo_dir(full_name)
    if not repo_dir:
        return None
    path = os.path.join(repo_dir, "pull_requests.json")
    if not os.path.exists(path):
        return None
    with open(path) as f:
        obj = json.load(f)
    prs = obj.get("data", obj) if isinstance(obj, dict) else obj
    for pr in prs:
        if pr.get("number") == pr_number:
            return pr.get("closed_at") or None
    return None


def hours_between(ts_start, ts_end):
    if not ts_start or not ts_end:
        return None
    try:
        delta = parse_date(ts_end) - parse_date(ts_start)
        return round(delta.total_seconds() / 3600, 2)
    except Exception:
        return None


# ── Core collection ───────────────────────────────────────────────────────────

def collect_pr_engagement(full_name, pr_number, pr_author, pr_created_at):
    owner, repo = full_name.split("/", 1)
    base = f"https://api.github.com/repos/{owner}/{repo}"

    # Issue-thread comments (general PR discussion)
    comments = fetch_all_pages(f"{base}/issues/{pr_number}/comments")

    # PR reviews (approve / request-changes / comment review submissions)
    reviews = fetch_all_pages(f"{base}/pulls/{pr_number}/reviews")

    # ── count metrics ─────────────────────────────────────────────────────
    n_comments = sum(
        1 for c in comments
        if not is_bot(c.get("user", {}).get("login", ""))
    )

    n_reviews = sum(
        1 for rv in reviews
        if rv.get("state", "") != "PENDING"
        and not is_bot(rv.get("user", {}).get("login", ""))
    )

    n_interactions = n_comments + n_reviews

    # ── first response (non-author, non-bot) ──────────────────────────────
    response_times = []

    for c in comments:
        login = c.get("user", {}).get("login", "")
        if login == pr_author or is_bot(login):
            continue
        ts = c.get("created_at")
        if ts:
            response_times.append(ts)

    for rv in reviews:
        if rv.get("state", "") == "PENDING":
            continue
        login = rv.get("user", {}).get("login", "")
        if login == pr_author or is_bot(login):
            continue
        ts = rv.get("submitted_at")
        if ts:
            response_times.append(ts)

    first_response_at = min(response_times) if response_times else None

    return {
        "n_comments":     n_comments,
        "n_reviews":      n_reviews,
        "n_interactions": n_interactions,
        "first_response_at": first_response_at,
        "time_to_first_response_hours": hours_between(pr_created_at, first_response_at),
    }


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    print("Loading newcomer PR outcomes...")
    df = pd.read_csv(PR_OUTCOMES, dtype={"pr_number": "Int64"})
    # Keep only PRs with a known number and that are closed/merged (open PRs
    # have no closed_at, so time-to-close is undefined)
    df = df.dropna(subset=["pr_number", "pr_created_at"])
    df["pr_number"] = df["pr_number"].astype(int)
    print(f"  {len(df):,} newcomer PRs to process")

    records = []
    total = len(df)

    for idx, row in enumerate(df.itertuples(index=False), 1):
        full_name  = row.full_name
        pr_number  = int(row.pr_number)
        pr_author  = row.author
        created_at = row.pr_created_at

        if idx % 50 == 0 or idx == 1:
            print(f"  [{idx}/{total}] {full_name} #{pr_number}")

        # closed_at from local JSON (no extra API call)
        closed_at = load_pr_closed_at(full_name, pr_number)

        engagement = collect_pr_engagement(full_name, pr_number, pr_author, created_at)

        records.append({
            "full_name":    full_name,
            "pr_number":    pr_number,
            "pr_author":    pr_author,
            "pr_state":     row.pr_state,
            "pr_merged":    row.pr_merged,
            "pr_created_at": created_at,
            "pr_closed_at": closed_at,
            "time_to_close_hours": hours_between(created_at, closed_at),
            **engagement,
        })

    out = pd.DataFrame(records)
    out.to_csv(OUTPUT_CSV, index=False)
    print(f"\nSaved {len(out):,} rows → {OUTPUT_CSV}")

    # Quick summary
    resp_defined = out["time_to_first_response_hours"].dropna()
    close_defined = out["time_to_close_hours"].dropna()
    print(f"\n  PRs with a first response : {len(resp_defined):,}")
    print(f"  Median time-to-response   : {resp_defined.median():.1f} h")
    print(f"  PRs with closed_at        : {len(close_defined):,}")
    print(f"  Median time-to-close      : {close_defined.median():.1f} h")
    print(f"  Median comments/PR        : {out['n_comments'].median():.1f}")
    print(f"  Median interactions/PR    : {out['n_interactions'].median():.1f}")


if __name__ == "__main__":
    main()
