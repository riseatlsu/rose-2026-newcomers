#!/usr/bin/env python3
"""
Master runner for the newcomers-ros pipeline.

Stages:
  1. Package Discovery  (scripts 00-08)  — ROS index → GitHub repo mapping
  2. Data Collection    (scripts 09-11)  — GitHub API fetch + exclusion filter
  3. Newcomer Analysis  (scripts 12-19)  — inflow, contributions, PR outcomes, plots

Run from project root:

  python run_pipeline.py                  # full pipeline
  python run_pipeline.py --from-collection  # skip discovery, run 09 onward
  python run_pipeline.py --from-analysis    # skip 00-11, run 12 onward
  python run_pipeline.py --skip-discovery   # same as --from-collection
"""

import os
import sys
import subprocess
import time
from pathlib import Path
from datetime import datetime

SCRIPT_DIR = Path(__file__).parent / "scripts"
PROJECT_ROOT = Path(__file__).parent

DISCOVERY_SCRIPTS = [
    "00_download_ros_index_json.py",
    "01_build_mapping_from_rosdistro.py",
    "02_join_index_with_rosdistro.py",
    "03_validate_and_stats.py",
    "04_analyze_resolved_packages.py",
    "05_fill_missing_from_index_html.py",
    "06_diagnose_unresolved.py",
    "07_extract_unique_repos.py",
    "08_repo_overlap_table.py",
]

COLLECTION_SCRIPTS = [
    "09_extract_repo_features_and_commits.py",
    "10_build_final_repo_dataset.py",
    "11_apply_exclusion_criteria.py",
    "12_newcomer_first_contributions.py",   # identifies newcomers from collected JSON
    "13_newcomer_pr_outcomes.py",            # joins newcomers to collected PR JSON
    "14_collect_pr_engagement.py",           # fetches PR comments/reviews from GitHub API
]

ANALYSIS_SCRIPTS = [
    "15_inflow.py",
    "16_plot_inflow.py",
    "17_plot_documentation_metrics.py",
    "18_plot_newcomers_stratified.py",
    "19_newcomer_success.py",
    "20_plot_newcomer_contributions.py",
    "21_correlation_analysis.py",
    "22_group_comparison_analysis.py",
    "23_pr_engagement_analysis.py",
]

# ============================================================================
# UTILITIES
# ============================================================================

def print_section(title, level=1):
    if level == 1:
        print("\n" + "=" * 80)
        print(f"  {title}")
        print("=" * 80)
    else:
        print("\n" + "-" * 80)
        print(f"  {title}")
        print("-" * 80)

def print_step(step_num, total, script_name):
    print(f"\n[{step_num}/{total}] {script_name}")
    print("   " + "─" * 76)

def print_status(status, message):
    symbols = {'ok': '✅', 'error': '❌', 'skip': '⊝', 'info': 'ℹ'}
    print(f"{symbols.get(status, '•')}  {message}")

def run_script(script_path):
    try:
        result = subprocess.run(
            [sys.executable, str(script_path)],
            cwd=PROJECT_ROOT,
            capture_output=False,
        )
        return result.returncode == 0
    except Exception as e:
        print_status('error', f"Exception: {e}")
        return False

def run_stage(label, scripts, skip=False):
    """Run a list of scripts as a named stage. Returns True if all succeeded."""
    print_section(label, level=1)

    if skip:
        print_status('skip', f"Skipping {label}")
        return True

    failed = []
    start = time.time()

    for idx, script in enumerate(scripts, 1):
        path = SCRIPT_DIR / script
        if not path.exists():
            print_status('skip', f"Not found, skipping: {script}")
            continue
        print_step(idx, len(scripts), script)
        if run_script(path):
            print_status('ok', "Completed successfully")
        else:
            print_status('error', "Failed — check output above")
            failed.append(script)

    elapsed = (time.time() - start) / 60
    print_section(f"{label} done ({elapsed:.1f} min)", level=2)

    if failed:
        print_status('error', f"Failed scripts: {', '.join(failed)}")
        return False

    print_status('ok', "All scripts in this stage completed successfully")
    return True

# ============================================================================
# MAIN
# ============================================================================

def print_welcome():
    print("\n")
    print("╔" + "═" * 78 + "╗")
    print("║" + "  NEWCOMERS-ROS PIPELINE".center(78) + "║")
    print("║" + "  Discovery → Collection (incl. newcomer ID + PR data) → Analysis".center(78) + "║")
    print("╚" + "═" * 78 + "╝\n")

def parse_args():
    args = sys.argv[1:]
    skip_discovery = '--skip-discovery' in args or '--from-collection' in args or '--from-analysis' in args
    skip_collection = '--from-analysis' in args
    return skip_discovery, skip_collection

def main():
    print_welcome()
    skip_discovery, skip_collection = parse_args()

    if skip_collection:
        print_status('info', "Starting from Stage 3 (Newcomer Analysis — scripts 12-19)")
    elif skip_discovery:
        print_status('info', "Starting from Stage 2 (Data Collection — scripts 09-11)")
    else:
        print_status('info', "Running full pipeline (scripts 00-19)")

    start = time.time()

    ok1 = run_stage("STAGE 1: Package Discovery  (00-08)", DISCOVERY_SCRIPTS,  skip=skip_discovery)
    ok2 = run_stage("STAGE 2: Data Collection   (09-14)", COLLECTION_SCRIPTS, skip=skip_collection)
    ok3 = run_stage("STAGE 3: Newcomer Analysis (15-23)", ANALYSIS_SCRIPTS)

    total = time.time() - start

    print_section("FINAL SUMMARY", level=1)
    print(f"\nCompleted at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Total time:   {total / 60:.1f} min\n")
    print_status('ok' if ok1 else ('skip' if skip_discovery else 'error'), "Stage 1: Package Discovery")
    print_status('ok' if ok2 else ('skip' if skip_collection else 'error'), "Stage 2: Data Collection")
    print_status('ok' if ok3 else 'error', "Stage 3: Newcomer Analysis")

    all_ok = (ok1 or skip_discovery) and (ok2 or skip_collection) and ok3
    print()
    if all_ok:
        print_status('ok', "Pipeline finished successfully.")
        print_status('info', f"Outputs: {PROJECT_ROOT / 'out'}  |  {PROJECT_ROOT / 'figs'}")
    else:
        print_status('error', "One or more stages failed — check output above.")

    sys.exit(0 if all_ok else 1)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n")
        print_status('error', "Interrupted by user.")
        sys.exit(1)
