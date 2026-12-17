"""Check local Markdown links and local HTML src/href references in README and docs."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HTML_RE = re.compile(r'(?:src|href)="([^"]+)"')
SKIP_PREFIXES = ("http://", "https://", "mailto:", "tel:", "#", "data:", "javascript:")


def _targets(text: str) -> list[str]:
    targets = [match.group(1) for match in LINK_RE.finditer(text)]
    targets.extend(match.group(1) for match in HTML_RE.finditer(text))
    return targets


def main() -> int:
    files = [ROOT / "README.md", ROOT / "CONTRIBUTING.md", ROOT / "SECURITY.md", ROOT / "CHANGELOG.md"]
    files.extend(sorted((ROOT / "docs").rglob("*.md")))
    errors: list[str] = []
    checked = 0
    for file in files:
        if not file.is_file():
            continue
        text = file.read_text(encoding="utf-8")
        in_code = False
        for target in _targets(text):
            lowered = target.lower()
            if lowered.startswith(SKIP_PREFIXES):
                continue
            clean = target.split("#", 1)[0].split("?", 1)[0]
            if not clean:
                continue
            # Ignore placeholders and template paths inside fenced examples.
            if any(token in clean for token in ("{", "}", "<", ">", "*")):
                continue
            resolved = (file.parent / clean).resolve()
            checked += 1
            if not resolved.exists():
                # Allow links to generated paths that are documented as future artifacts only when relative to root.
                errors.append(f"{file.relative_to(ROOT)}: missing target '{target}'")
            if in_code:
                continue
    if errors:
        print("Docs link check failed:")
        for error in errors:
            print(" -", error)
        return 1
    print(f"Docs link check passed ({checked} local references).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
