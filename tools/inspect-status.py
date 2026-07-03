#!/usr/bin/env python3
"""Print computed CVS emblem decisions for a directory."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cvs_filemanager_icons_core import directory_status  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(f"usage: {argv[0]} DIRECTORY", file=sys.stderr)
        return 2
    directory = os.path.abspath(argv[1])
    for path, emblem in sorted(directory_status(directory).items()):
        print(f"{emblem:16s} {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
