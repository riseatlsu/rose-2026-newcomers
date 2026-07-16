"""
09b_fetch_wiki_flag.py

Fetch the has_wiki flag for each repository from the GitHub API and save it
as a snapshot JSON alongside the other per-repo files collected by script 09.

The `has_wiki` field is part of the standard GET /repos/{owner}/{repo} response
but was not retained when general_info.json was originally written.

Input:
  out/repos/github_repos_unique.csv   — repo list (full_name column)

Output (per repo):
  scripts/data/ros_robotics_data/<owner>__<repo>/has_wiki.json
"""

import os
import sys
import csv
import json
import time
import re
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("GITHUB_TOKEN")
if not TOKEN:
    raise ValueError("GITHUB_TOKEN not set. Add it to your .env file.")

HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT  = os.path.join(SCRIPT_DIR, "..")
REPOS_CSV  = os.path.join(REPO_ROOT, "out", "repos", "github_repos_unique.csv")
DATA_ROOT  = os.path.join(SCRIPT_DIR, "data", "ros_robotics_data")

REQUEST_SLEEP = 0.25


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def save_snapshot(data, path: str, meta: dict):
    snapshot = {
        "_meta": {"fetched_at": utc_now_iso(), **meta},
        "data": data,
    }
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(snapshot, f, indent=2, ensure_ascii=False)


def load_repos(csv_path: str) -> list[tuple[str, str]]:
    repos = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            full_name = (row.get("full_name") or "").strip()
            if not full_name:
                # fall back to parsing html_url / url
                for key in ("html_url", "repo_url", "url"):
                    v = (row.get(key) or "").strip()
                    m = re.search(r"github\.com/([^/]+)/([^/#?.]+)", v)
                    if m:
                        full_name = f"{m.group(1)}/{m.group(2)}"
                        break
            if "/" in full_name:
                owner, repo = full_name.split("/", 1)
                repos.append((owner.strip(), repo.strip()))
    return repos


def fetch_has_wiki(owner: str, repo: str) -> bool | None:
    url = f"https://api.github.com/repos/{owner}/{repo}"
    time.sleep(REQUEST_SLEEP)
    r = requests.get(url, headers=HEADERS)
    if r.status_code == 200:
        return r.json().get("has_wiki")
    print(f"  [WARN] {r.status_code} for {owner}/{repo}: {r.text[:120]}")
    return None


def main():
    repos = load_repos(REPOS_CSV)
    print(f"[INFO] {len(repos)} repos to process")

    skipped = 0
    fetched = 0
    failed  = 0

    for owner, repo in repos:
        folder   = os.path.join(DATA_ROOT, f"{owner}__{repo}")
        out_path = os.path.join(folder, "has_wiki.json")

        if os.path.exists(out_path):
            skipped += 1
            continue

        has_wiki = fetch_has_wiki(owner, repo)

        if has_wiki is None:
            failed += 1
            continue

        save_snapshot(
            {"has_wiki": has_wiki},
            out_path,
            {"owner": owner, "repo": repo, "endpoint": f"/repos/{owner}/{repo}"},
        )
        print(f"  [OK] {owner}/{repo} → has_wiki={has_wiki}")
        fetched += 1

    print(f"\n[DONE] fetched={fetched}  skipped(cached)={skipped}  failed={failed}")


if __name__ == "__main__":
    main()
