"""Prompt/agent registry with SHA-256 locking to detect drift."""

from __future__ import annotations

import hashlib
import json
import pathlib
from typing import Any

_LOCK_FILE = pathlib.Path(__file__).parents[3] / "config" / "registry.lock"


def _load_lock() -> dict[str, Any]:
    if _LOCK_FILE.exists():
        with open(_LOCK_FILE) as f:
            result: dict[str, Any] = json.load(f)
            return result
    return {"version": 1, "entries": {}}


def _save_lock(data: dict[str, Any]) -> None:
    _LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(_LOCK_FILE, "w") as f:
        json.dump(data, f, indent=2)


def sha256_of(content: str) -> str:
    return hashlib.sha256(content.encode()).hexdigest()


def register(name: str, content: str) -> str:
    """Register a prompt/agent by name; return its SHA-256. Updates lock file."""
    digest = sha256_of(content)
    data = _load_lock()
    data["entries"][name] = digest
    _save_lock(data)
    return digest


def check(name: str, content: str) -> tuple[bool, str]:
    """Return (ok, message). ok=False means content has drifted from registry."""
    data = _load_lock()
    expected = data.get("entries", {}).get(name)
    if expected is None:
        return False, f"\'{name}\' not in registry — run register() first"
    actual = sha256_of(content)
    if actual != expected:
        return False, f"\'{name}\' drifted: expected {expected[:12]}, got {actual[:12]}"
    return True, "ok"


def list_entries() -> dict[str, str]:
    """Return all registered names and their SHA-256 digests."""
    entries: dict[str, str] = _load_lock().get("entries", {})
    return entries


def remove(name: str) -> bool:
    """Remove a name from the registry. Returns True if it existed."""
    data = _load_lock()
    if name in data.get("entries", {}):
        del data["entries"][name]
        _save_lock(data)
        return True
    return False
