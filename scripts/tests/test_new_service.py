import shutil
import subprocess
from importlib.metadata import version
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    (tmp_path / "scripts").mkdir()
    (tmp_path / "services").mkdir()
    (tmp_path / ".venv").symlink_to(ROOT / ".venv", target_is_directory=True)
    (tmp_path / "libs/ideacommon").mkdir(parents=True)
    for file in (
        "scripts/new_service.sh", "scripts/new_service.py", "docker-compose.yml",
        "libs/ideacommon/pyproject.toml",
    ):
        shutil.copy2(ROOT / file, tmp_path / file)
    return tmp_path


def generate(repository: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(repository / "scripts/new_service.sh"), *arguments],
        cwd=repository.parent, capture_output=True, text=True, timeout=10, check=False,
    )


def test_generation_preserves_existing_readme_and_compose(repository: Path) -> None:
    target = repository / "services/sample-api"
    target.mkdir()
    (target / "README.md").write_text("# Existing module documentation\n")
    compose = repository / "docker-compose.yml"
    original = compose.read_bytes()

    result = generate(repository, "sample-api", "M42")
    assert result.returncode == 0, result.stderr
    assert compose.read_bytes() == original
    assert (target / "README.md").read_text() == "# Existing module documentation\n"
    assert 'MODULE_ID = "M42"' in (target / "src/main.py").read_text()
    for layer in ("routes", "services", "repositories"):
        assert (target / f"src/{layer}/__init__.py").read_text() == ""
    requirements = (target / "requirements.txt").read_text().splitlines()
    assert f"fastapi=={version('fastapi')}" in requirements
    assert f"uvicorn=={version('uvicorn')}" in requirements
    assert not any(line.startswith(("pytest", "ruff", "mypy")) for line in requirements)
    dockerfile = (target / "Dockerfile").read_text()
    assert dockerfile.count("FROM python:3.12-slim@sha256:") == 2
    assert "COPY libs/ideacommon/" in dockerfile
    assert "USER app\nEXPOSE 8000" in dockerfile

    result = generate(repository, "sample-api", "M43", "--compose")
    assert result.returncode != 0
    assert "already contains files" in result.stderr
    assert 'MODULE_ID = "M42"' in (target / "src/main.py").read_text()
    assert compose.read_bytes() == original


def test_compose_is_opt_in_and_port_is_on_host(repository: Path) -> None:
    path = repository / "docker-compose.yml"
    original = yaml.safe_load(path.read_text())
    result = generate(repository, "sample-api", "M42", "--compose", "8081")
    assert result.returncode == 0, result.stderr

    config = yaml.safe_load(path.read_text())
    service = config["services"].pop("sample-api")
    assert config == original
    assert service["build"]["context"] == "."
    assert service["build"]["dockerfile"] == "services/sample-api/Dockerfile"
    assert service["ports"] == ["127.0.0.1:8081:8000"]


@pytest.mark.parametrize(
    "arguments",
    [
        ("../escape", "M42"),
        ("sample-api-", "M42"),
        ("sample-api", 'M42"'),
        ("sample-api", "M42", "65536"),
        ("postgres", "M42", "--compose"),
    ],
)
def test_invalid_generation_does_not_create_files(
    repository: Path, arguments: tuple[str, ...],
) -> None:
    compose = repository / "docker-compose.yml"
    original = compose.read_bytes()
    result = generate(repository, *arguments)
    assert result.returncode != 0
    assert not list((repository / "services").iterdir())
    assert compose.read_bytes() == original
