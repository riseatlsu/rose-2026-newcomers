#!/usr/bin/env python3
# -*- coding: utf-8 -*-

__author__  = "Elijah Phifer"
__contact__ = "elijah.phifer@lsu.edu"

"""
19_contributing_llm_analysis.py

Use an LLM to classify attributes present in each repository's CONTRIBUTING
file.  For every repo that has a contributing.md snapshot on disk the script
sends the file content to the configured LLM and asks it to answer True/False
for each attribute defined in scripts/tables/contributing_attributes.json.

Inputs:
  scripts/data/ros_robotics_data/<owner>__<repo>/contributing.md  — raw text
  scripts/tables/contributing_attributes.json                     — attribute definitions

Output:
  out/contributing_llm_analysis.csv  — one row per repo, one column per attribute

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SWAPPING THE LLM
  Set the CONTRIBUTING_LLM_PROVIDER env var (default: "anthropic").
  Implement a new subclass of LLMProvider and register it in PROVIDERS.

CHANGING THE PROMPT
  Edit build_prompt() below.  The function receives the contributing file
  text and the list of attribute dicts; return whatever string you want sent
  to the model.  The response must still be a JSON object whose keys match the
  attribute "key" fields and whose values are true/false booleans.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

import abc
import csv
import json
import os
import re
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

load_dotenv()

# ─── paths ────────────────────────────────────────────────────────────────────
SCRIPT_DIR       = Path(__file__).parent
REPO_ROOT        = SCRIPT_DIR.parent
DATA_ROOT        = SCRIPT_DIR / "data" / "ros_robotics_data"
ATTRIBUTES_JSON  = SCRIPT_DIR / "tables" / "contributing_attributes.json"
OUT_CSV          = REPO_ROOT / "out" / "contributing_llm_analysis.csv"

# ─── configuration ────────────────────────────────────────────────────────────
# Which provider to use.  Override by setting CONTRIBUTING_LLM_PROVIDER in .env
# or the shell.  Supported: "anthropic", "openai"
PROVIDER_NAME    = os.getenv("CONTRIBUTING_LLM_PROVIDER", "anthropic")

# Requests per minute soft cap (provider-level rate limiting fallback).
# The providers also handle 429 retries automatically.
SLEEP_BETWEEN_REPOS = float(os.getenv("CONTRIBUTING_SLEEP", "1.0"))


# ─── prompt ───────────────────────────────────────────────────────────────────
def build_prompt(content: str, attributes: list[dict]) -> str:
    """
    Build the prompt sent to the LLM.

    Modify this function freely — the only contract is that the model's
    response must be a valid JSON object with each attribute "key" mapped to a
    boolean (true/false).
    """
    attribute_lines = "\n".join(
        f'  "{a["key"]}": {a["description"]}'
        for a in attributes
    )
    return f"""You are a research assistant analyzing open-source software CONTRIBUTING files.

Your task is to read the CONTRIBUTING file below and determine whether each of the following attributes is present.

Attributes to classify:
{attribute_lines}

Instructions:
- Answer true if the attribute is clearly present in the file.
- Answer false if the attribute is absent or only vaguely implied.
- Return ONLY a JSON object with exactly these keys and boolean values.
- Do not include any explanation, markdown formatting, or extra text.

CONTRIBUTING file content:
---
{content}
---

JSON response:"""


# ─── LLM provider interface ───────────────────────────────────────────────────
class LLMProvider(abc.ABC):
    """Abstract base class for LLM backends."""

    @abc.abstractmethod
    def classify(self, prompt: str) -> str:
        """Send prompt and return the raw text response from the model."""


class AnthropicProvider(LLMProvider):
    """
    Anthropic Claude via the official anthropic SDK.

    Required env var: ANTHROPIC_API_KEY
    Optional env var: CONTRIBUTING_ANTHROPIC_MODEL (default: claude-haiku-4-5-20251001)
    """

    DEFAULT_MODEL = "claude-haiku-4-5-20251001"
    MAX_TOKENS    = 512

    def __init__(self):
        try:
            import anthropic  # noqa: F401 (deferred import so other providers work without it)
            self._anthropic = anthropic
        except ImportError as e:
            raise ImportError(
                "anthropic SDK not installed. Run: pip install anthropic"
            ) from e

        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY is not set.")

        self._model  = os.getenv("CONTRIBUTING_ANTHROPIC_MODEL", self.DEFAULT_MODEL)
        self._client = self._anthropic.Anthropic(api_key=api_key)

    def classify(self, prompt: str) -> str:
        message = self._client.messages.create(
            model=self._model,
            max_tokens=self.MAX_TOKENS,
            messages=[{"role": "user", "content": prompt}],
        )
        return message.content[0].text.strip()


class OpenAIProvider(LLMProvider):
    """
    OpenAI chat models via the official openai SDK.

    Required env var: OPENAI_API_KEY
    Optional env var: CONTRIBUTING_OPENAI_MODEL (default: gpt-4o-mini)
    """

    DEFAULT_MODEL = "gpt-4o-mini"
    MAX_TOKENS    = 512

    def __init__(self):
        try:
            import openai  # noqa: F401
            self._openai = openai
        except ImportError as e:
            raise ImportError(
                "openai SDK not installed. Run: pip install openai"
            ) from e

        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY is not set.")

        self._model  = os.getenv("CONTRIBUTING_OPENAI_MODEL", self.DEFAULT_MODEL)
        self._client = self._openai.OpenAI(api_key=api_key)

    def classify(self, prompt: str) -> str:
        response = self._client.chat.completions.create(
            model=self._model,
            max_tokens=self.MAX_TOKENS,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.choices[0].message.content.strip()


# Registry — add new providers here
PROVIDERS: dict[str, type[LLMProvider]] = {
    "anthropic": AnthropicProvider,
    "openai":    OpenAIProvider,
}


def get_provider(name: str) -> LLMProvider:
    name = name.lower()
    if name not in PROVIDERS:
        raise ValueError(
            f"Unknown provider '{name}'. Available: {list(PROVIDERS.keys())}"
        )
    return PROVIDERS[name]()


# ─── helpers ──────────────────────────────────────────────────────────────────
def load_attributes() -> list[dict]:
    with open(ATTRIBUTES_JSON, encoding="utf-8") as f:
        return json.load(f)


def find_contributing_files() -> list[tuple[str, Path]]:
    """Return list of (owner/repo, path) for all repos that have contributing.md."""
    results = []
    for folder in sorted(DATA_ROOT.iterdir()):
        if not folder.is_dir():
            continue
        md_path = folder / "contributing.md"
        if md_path.exists():
            # folder name is owner__repo
            full_name = folder.name.replace("__", "/", 1)
            results.append((full_name, md_path))
    return results


def parse_llm_response(text: str, attributes: list[dict]) -> dict[str, Any]:
    """Extract the JSON object from the LLM response and coerce values to bool."""
    # Strip possible markdown fences
    text = re.sub(r"```(?:json)?", "", text).strip().rstrip("`").strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        # Fallback: try to find the first {...} block
        m = re.search(r"\{[^}]+\}", text, re.DOTALL)
        if m:
            data = json.loads(m.group())
        else:
            raise ValueError(f"Could not parse JSON from response: {text[:200]}")

    result = {}
    for attr in attributes:
        key = attr["key"]
        raw = data.get(key)
        if isinstance(raw, bool):
            result[key] = raw
        elif isinstance(raw, str):
            result[key] = raw.strip().lower() in ("true", "yes", "1")
        else:
            result[key] = None  # model failed to answer this attribute
    return result


def load_existing_results(out_path: Path) -> set[str]:
    """Return set of repo full_names already present in the output CSV."""
    if not out_path.exists():
        return set()
    with open(out_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return {row["repo"] for row in reader}


# ─── main ─────────────────────────────────────────────────────────────────────
def main():
    attributes = load_attributes()
    attr_keys  = [a["key"] for a in attributes]

    contributing_files = find_contributing_files()
    print(f"[INFO] Found {len(contributing_files)} repos with contributing.md")

    already_done = load_existing_results(OUT_CSV)
    pending = [
        (repo, path)
        for repo, path in contributing_files
        if repo not in already_done
    ]
    print(f"[INFO] {len(already_done)} already processed — {len(pending)} remaining")

    if not pending:
        print("[INFO] Nothing to do.")
        return

    provider = get_provider(PROVIDER_NAME)
    print(f"[INFO] Using LLM provider: {PROVIDER_NAME}")

    fieldnames = ["repo"] + attr_keys
    write_header = not OUT_CSV.exists()

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)

    with open(OUT_CSV, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if write_header:
            writer.writeheader()

        for i, (repo, md_path) in enumerate(pending, start=1):
            print(f"[{i}/{len(pending)}] {repo}", end="  ", flush=True)

            content = md_path.read_text(encoding="utf-8", errors="replace")
            prompt  = build_prompt(content, attributes)

            try:
                response = provider.classify(prompt)
                parsed   = parse_llm_response(response, attributes)
                row = {"repo": repo, **parsed}
                writer.writerow(row)
                f.flush()

                summary = " | ".join(
                    f"{k}={'Y' if v else ('N' if v is False else '?')}"
                    for k, v in parsed.items()
                )
                print(f"[OK] {summary}")

            except Exception as exc:
                print(f"[ERROR] {exc}")
                row = {"repo": repo, **{k: None for k in attr_keys}}
                writer.writerow(row)
                f.flush()

            if i < len(pending):
                time.sleep(SLEEP_BETWEEN_REPOS)

    print(f"\n[DONE] Results written to {OUT_CSV}")


if __name__ == "__main__":
    main()
