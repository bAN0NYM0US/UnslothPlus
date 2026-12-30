#!/usr/bin/env python3
"""Bump the UnslothPlus X.Y.Z version in .unslothplus/version.txt.

Scheme (independent counters, no resets):
  X - Unsloth upstream updates        (bumped by sync-upstream.yml on merge)
  Y - Avalon / Strata / Maya updates  (bumped by monitor-engines.yml)
  Z - UnslothPlus fixes/features      (bump manually before committing)

Launch build history: v1.0.0 latest Unsloth, v1.1.0 Strata update,
v1.2.0 Maya hybrid, v1.2.1 Usage tracker, v1.3.1 Avalon engine.

Usage: python3 .unslothplus/bump_version.py <x|y|z>
Prints the new version.
"""

import sys
from pathlib import Path


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in ("x", "y", "z"):
        print("usage: bump_version.py <x|y|z>", file=sys.stderr)
        return 2
    path = Path(__file__).resolve().parent / "version.txt"
    parts = path.read_text(encoding="utf-8").strip().split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        print(f"bad version in {path}: {parts!r}", file=sys.stderr)
        return 1
    index = "xyz".index(sys.argv[1])
    nums = [int(p) for p in parts]
    nums[index] += 1
    new = ".".join(str(n) for n in nums)
    path.write_text(new + "\n", encoding="utf-8")
    print(new)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
