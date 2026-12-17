"""Verify that a built wheel contains the committed web build, embed widget and protocol schema."""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

REQUIRED = [
    "avatar/static/dist/index.html",
    "avatar/static/dist/embed/avatar-widget.js",
    "avatar/protocol/avatar-presence-v1.schema.json",
]


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: check_wheel.py <wheel>")
        return 2
    wheel = Path(sys.argv[1])
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
    missing = [name for name in REQUIRED if name not in names]
    assets = [name for name in names if name.startswith("avatar/static/dist/assets/")]
    if not any(name.endswith(".js") for name in assets) or not any(name.endswith(".css") for name in assets):
        missing.append("avatar/static/dist/assets/*.js and *.css")
    if missing:
        print("Wheel check failed; missing:")
        for item in missing:
            print(" -", item)
        return 1
    print(f"Wheel check passed ({len(names)} files, {len(assets)} static assets).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
