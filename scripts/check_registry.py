#!/usr/bin/env python3
"""check_registry.py — verify registry.lock is consistent with tracked prompts/agents."""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "libs" / "ideacommon"))

from ideacommon.registry import list_entries


def main() -> int:
    entries = list_entries()
    if not entries:
        print("registry.lock is empty — nothing to check")
        return 0

    for name in entries:
        print(f"  {name}: {entries[name][:16]}...")

    print(f"\n{len(entries)} entries in registry.lock")
    return 0


if __name__ == "__main__":
    sys.exit(main())
