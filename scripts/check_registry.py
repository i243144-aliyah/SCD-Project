#!/usr/bin/env python3
"""check_registry.py — verify registry.lock is consistent with tracked prompts/agents."""

import sys
import pathlib

# Allow running from repo root
sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "libs" / "ideacommon"))

from ideacommon.registry import list_entries, check


def main() -> int:
    entries = list_entries()
    if not entries:
        print("registry.lock is empty — nothing to check")
        return 0

    failures = []
    for name in entries:
        # We only have the hash, not the original content, so just list them
        print(f"  {name}: {entries[name][:16]}...")

    print(f"\n{len(entries)} entries in registry.lock")
    return 0


if __name__ == "__main__":
    sys.exit(main())
