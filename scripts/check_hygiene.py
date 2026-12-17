"""Optional repository story-hygiene check.

Patterns are supplied at runtime through AVATAR_STORY_DENYLIST (comma separated) so the repository
itself never stores the terms being screened. An empty variable makes this a no-op that exits 0.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", ".venv", "node_modules", "static", "dist", "test-results", "playwright-report", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
SKIP_FILES = {"uv.lock", "package-lock.json"}
TEXT_SUFFIXES = {".md", ".py", ".ts", ".js", ".mjs", ".json", ".toml", ".yml", ".yaml", ".html", ".css", ".svg", ".txt", ".ps1", ".sh", ".example"}


def main() -> int:
    raw = os.environ.get("AVATAR_STORY_DENYLIST", "").strip()
    if not raw:
        print("Story hygiene check skipped (AVATAR_STORY_DENYLIST is empty).")
        return 0
    patterns = [item.strip().lower() for item in raw.split(",") if item.strip()]
    hits: list[str] = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or path.name in SKIP_FILES:
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts):
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES and not path.name.startswith(".env"):
            continue
        if path.name == "check_hygiene.py":
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore").lower()
        except OSError:
            continue
        for pattern in patterns:
            if pattern in text:
                hits.append(f"{path.relative_to(ROOT)} matches one denylisted pattern")
    if hits:
        print("Story hygiene check failed:")
        for hit in hits:
            print(" -", hit)
        return 1
    print(f"Story hygiene check passed ({len(patterns)} patterns).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
