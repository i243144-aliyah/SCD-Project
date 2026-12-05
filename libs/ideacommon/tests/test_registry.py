"""Tests for ideacommon registry (uses a temp lock file)."""

from collections.abc import Generator
from pathlib import Path

import ideacommon.registry as reg_module
import pytest
from ideacommon.registry import check, list_entries, register, remove, sha256_of


@pytest.fixture(autouse=True)
def tmp_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[Path, None, None]:
    lock_file = tmp_path / "registry.lock"
    lock_file.write_text('{"version": 1, "entries": {}}')
    monkeypatch.setattr(reg_module, "_LOCK_FILE", lock_file)
    yield lock_file


def test_register_and_check_ok() -> None:
    content = "my prompt text"
    digest = register("test_prompt", content)
    assert len(digest) == 64
    ok, _msg = check("test_prompt", content)
    assert ok is True


def test_check_drifted() -> None:
    register("agent_a", "original content")
    ok, msg = check("agent_a", "modified content")
    assert ok is False
    assert "drifted" in msg


def test_check_missing() -> None:
    ok, msg = check("nonexistent", "anything")
    assert ok is False
    assert "not in registry" in msg


def test_list_entries() -> None:
    register("p1", "content1")
    register("p2", "content2")
    entries = list_entries()
    assert "p1" in entries
    assert "p2" in entries


def test_remove() -> None:
    register("to_remove", "content")
    assert "to_remove" in list_entries()
    removed = remove("to_remove")
    assert removed is True
    assert "to_remove" not in list_entries()


def test_remove_nonexistent() -> None:
    assert remove("does_not_exist") is False


def test_sha256_deterministic() -> None:
    h1 = sha256_of("hello")
    h2 = sha256_of("hello")
    assert h1 == h2
    assert h1 != sha256_of("world")
