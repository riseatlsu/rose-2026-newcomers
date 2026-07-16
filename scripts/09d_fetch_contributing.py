"""
09d_fetch_contributing.py

Fetch the raw text of each repository's CONTRIBUTING file from the GitHub
Contents API and save it as a per-repo JSON snapshot.

Only repos where has_contributing=True in filtered_repo_dataset.csv are
queried. Candidate file paths are tried in priority order; the first match
wins.

Input:
  out/repos/github_repos_unique.csv          — repo list (full_name column)
  out/filtered_repo_dataset.csv              — used to skip repos without a
                                               CONTRIBUTING file

Output (per repo that has a CONTRIBUTING file):
  scripts/data/ros_robotics_data/<owner>__<repo>/contributing.md   — raw file text
"""

import os
import csv
import time
import re
import base64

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

SCRIPT_DIR   = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT    = os.path.join(SCRIPT_DIR, "..")
REPOS_CSV    = os.path.join(REPO_ROOT, "out", "repos", "github_repos_unique.csv")
FEATURES_CSV = os.path.join(REPO_ROOT, "out", "filtered_repo_dataset.csv")
DATA_ROOT    = os.path.join(SCRIPT_DIR, "data", "ros_robotics_data")

REQUEST_SLEEP = 0.25

# Tried in order; first 200 response wins.
CANDIDATE_PATHS = [
    "CONTRIBUTING.md",
    ".github/CONTRIBUTING.md",
    "CONTRIBUTING.rst",
    "CONTRIBUTING",
    "CONTRIBUTING.txt",
    "docs/CONTRIBUTING.md",
]


def load_repos(csv_path: str) -> list[tuple[str, str]]:
    repos = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            full_name = (row.get("full_name") or "").strip()
            if not full_name:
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


def load_has_contributing(csv_path: str) -> set[str]:
    """Return set of 'owner/repo' keys where has_contributing is True."""
    result = set()
    if not os.path.exists(csv_path):
        return result
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            val = str(row.get("has_contributing", "")).strip().lower()
            if val in ("true", "1", "yes"):
                owner = (row.get("Owner") or "").strip()
                name  = (row.get("Name") or "").strip()
                if owner and name:
                    result.add(f"{owner}/{name}")
    return result


def fetch_contributing(owner: str, repo: str) -> tuple[str, str] | None:
    """Try each candidate path; return (path, raw_text) for the first hit."""
    for candidate in CANDIDATE_PATHS:
        url = f"https://api.github.com/repos/{owner}/{repo}/contents/{candidate}"
        time.sleep(REQUEST_SLEEP)
        r = requests.get(url, headers=HEADERS)
        if r.status_code == 200:
            payload = r.json()
            encoding = payload.get("encoding", "")
            content_b64 = payload.get("content", "")
            if encoding == "base64" and content_b64:
                raw = base64.b64decode(content_b64).decode("utf-8", errors="replace")
                return candidate, raw
        elif r.status_code not in (404, 403):
            print(f"  [WARN] {r.status_code} for {owner}/{repo}/{candidate}: {r.text[:80]}")
    return None


def main():
    repos         = load_repos(REPOS_CSV)
    has_contrib   = load_has_contributing(FEATURES_CSV)

    eligible = [(o, r) for o, r in repos if f"{o}/{r}" in has_contrib]
    print(f"[INFO] {len(repos)} total repos — {len(eligible)} have has_contributing=True")

    skipped = 0
    fetched = 0
    failed  = 0
    not_found = 0

    for i, (owner, repo) in enumerate(eligible, start=1):
        folder   = os.path.join(DATA_ROOT, f"{owner}__{repo}")
        out_path = os.path.join(folder, "contributing.md")

        if os.path.exists(out_path):
            skipped += 1
            continue

        print(f"[{i}/{len(eligible)}] {owner}/{repo}")
        result = fetch_contributing(owner, repo)

        if result is None:
            print(f"  [MISS] No CONTRIBUTING file found at any candidate path")
            not_found += 1
            continue

        found_path, raw_text = result
        os.makedirs(folder, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(raw_text)
        print(f"  [OK] {found_path} ({len(raw_text):,} chars)")
        fetched += 1

    print(
        f"\n[DONE] fetched={fetched}  skipped(cached)={skipped}"
        f"  not_found={not_found}  failed={failed}"
    )


if __name__ == "__main__":
    main()
