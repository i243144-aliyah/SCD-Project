import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CI = ROOT / "scripts/ci_local.sh"


def test_checkout_rejects_non_main_branch() -> None:
    result = subprocess.run(
        [str(CI), "checkout"],
        env={**os.environ, "GIT_BRANCH": "origin/feature", "IMAGE_TAG": ""},
        capture_output=True, text=True, timeout=10, check=False,
    )
    assert result.returncode == 1
    assert "CI deploys only main." in result.stderr


def test_smoke_can_fail_without_accessing_cluster() -> None:
    result = subprocess.run(
        [str(CI), "smoke"],
        env={**os.environ, "FORCE_SMOKE_FAIL": "1", "IMAGE_TAG": ""},
        capture_output=True, text=True, timeout=10, check=False,
    )
    assert result.returncode == 1
    assert "FAIL smoke intentionally (FORCE_SMOKE_FAIL=1)" in result.stderr
