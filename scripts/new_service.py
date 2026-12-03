"""Generate a FastAPI service using the repository's installed dependency versions."""

import argparse
import fcntl
import os
import re
import sys
import tomllib
from collections.abc import Iterator
from contextlib import contextmanager
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path
from tempfile import NamedTemporaryFile

import yaml
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parents[1]
PYTHON_IMAGE = (
    "python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"
)

MAIN = '''"""FastAPI entry point for {service}."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from ideacommon.config import load_settings
from ideacommon.errors import install_error_handlers
from ideacommon.health import make_health_router
from ideacommon.logging import configure_logging
from ideacommon.metrics import install_metrics

SERVICE_NAME = "{service}"
MODULE_ID = "{module}"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging(SERVICE_NAME)
    yield


def create_app() -> FastAPI:
    settings = load_settings()
    app = FastAPI(
        title=SERVICE_NAME, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None,
    )
    install_error_handlers(app)
    install_metrics(app)
    app.include_router(
        make_health_router(SERVICE_NAME, settings=settings, module_id=MODULE_ID),
    )
    return app


app = create_app()
'''

HEALTH_TEST = '''"""Verify the shared endpoints of the {service} service."""

from importlib import import_module

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_health_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_SHA", "test-sha")
    app = import_module("services.{service}.src.main").create_app()
    transport = ASGITransport(app)
    async with AsyncClient(transport=transport, base_url="http://service.test") as client:
        assert (await client.get("/health")).json() == {{"status": "ok"}}
        assert (await client.get("/ready")).json() == {{"status": "ready"}}
        assert (await client.get("/meta")).json() == {{
            "service": "{service}", "module_id": "{module}", "version": "test-sha",
        }}
        metrics = await client.get("/metrics")
        assert metrics.status_code == 200
        assert "http_requests_total" in metrics.text
'''

DOCKERFILE = '''FROM {image} AS build
WORKDIR /app
COPY services/{service}/requirements.txt .
COPY libs/ideacommon/ ./libs/ideacommon/
COPY config/pricing.yaml ./config/pricing.yaml
ARG PIP_INDEX_URL
ARG PIP_TRUSTED_HOST
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt ./libs/ideacommon

FROM {image}
RUN useradd -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY services/{service}/src/ ./src/
ARG GIT_SHA=unknown
ENV GIT_SHA=$GIT_SHA
USER app
EXPOSE 8000
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
'''

COMPOSE_BLOCK = '''  {service}:
    build:
      context: .
      dockerfile: services/{service}/Dockerfile
      args:
        GIT_SHA: ${{GIT_SHA:-unknown}}
    ports:
      - "127.0.0.1:{port}:8000"

'''


@contextmanager
def lock_repository(root: Path) -> Iterator[None]:
    # Lock the services directory itself, so the lock leaves no file in the checkout.
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(directory, fcntl.LOCK_EX)
        yield
    finally:
        os.close(directory)


def pinned_requirements(root: Path) -> str:
    with (root / "libs/ideacommon/pyproject.toml").open("rb") as file:
        requirements = [*tomllib.load(file)["project"]["dependencies"], "uvicorn"]
    pins: dict[str, str] = {}
    while requirements:
        requirement = Requirement(requirements.pop())
        if requirement.marker and not requirement.marker.evaluate({"extra": ""}):
            continue
        name = canonicalize_name(requirement.name)
        try:
            installed = distribution(name)
        except PackageNotFoundError:
            raise ValueError(f"{name} is missing from .venv. Run make venv.") from None
        if not requirement.specifier.contains(installed.version, prereleases=True):
            raise ValueError(f"{name} {installed.version} does not satisfy {requirement}")
        if name not in pins:
            pins[name] = installed.version
            requirements.extend(installed.requires or ())
    return "".join(f"{name}=={version}\n" for name, version in sorted(pins.items()))


def update_compose(compose: Path, service: str, port: int) -> str:
    text = compose.read_text(encoding="utf-8")
    config = yaml.safe_load(text)
    if service in config["services"]:
        raise ValueError(f"Compose service already exists: {service}")
    offset = text.index("\nvolumes:\n") + 1
    return text[:offset] + COMPOSE_BLOCK.format(service=service, port=port) + text[offset:]


def generate(root: Path, service: str, module: str, port: int, compose: bool) -> None:
    services = root / "services"
    target = services / service
    compose_path = root / "docker-compose.yml"
    if target.is_symlink():
        raise ValueError(f"Service directory is a symlink: {target}")
    if target.exists() and (
        not target.is_dir() or any(entry.name != "README.md" for entry in target.iterdir())
    ):
        raise ValueError(f"Service directory already contains files: {target}")
    compose_text = update_compose(compose_path, service, port) if compose else None
    files = {
        "src/__init__.py": "",
        "src/main.py": MAIN.format(service=service, module=module),
        "src/routes/__init__.py": "",
        "src/services/__init__.py": "",
        "src/repositories/__init__.py": "",
        "tests/test_health.py": HEALTH_TEST.format(service=service, module=module),
        "requirements.txt": pinned_requirements(root),
        "Dockerfile": DOCKERFILE.format(image=PYTHON_IMAGE, service=service),
    }
    created: list[Path] = []
    try:
        for name, content in files.items():
            path = target / name
            directories = [parent for parent in path.parents if parent.is_relative_to(target)]
            for directory in reversed(directories):
                if not directory.exists():
                    directory.mkdir()
                    created.append(directory)
            with path.open("x", encoding="utf-8") as file:
                created.append(path)
                file.write(content)
        if compose_text is not None:
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=root, delete=False,
            ) as file:
                temporary = Path(file.name)
                try:
                    file.write(compose_text)
                    file.close()
                    temporary.chmod(compose_path.stat().st_mode & 0o777)
                    temporary.replace(compose_path)
                finally:
                    temporary.unlink(missing_ok=True)
    except OSError:
        for path in reversed(created):
            if path.is_dir():
                path.rmdir()
            else:
                path.unlink()
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("service", metavar="dir-name")
    parser.add_argument("module", metavar="module-id")
    parser.add_argument("port", nargs="?", type=int, default=8000, help="host port for Compose")
    parser.add_argument("--compose", action="store_true", help="add the service to Compose")
    args = parser.parse_intermixed_args()
    if not re.fullmatch(r"[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?", args.service):
        parser.error("dir-name must be a lowercase DNS label starting with a letter")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", args.module):
        parser.error("module-id must start with a letter and contain letters, digits, _, or -")
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    try:
        with lock_repository(ROOT / "services"):
            generate(ROOT, args.service, args.module, args.port, args.compose)
    except (ValueError, OSError) as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(1) from None
    print(f"Generated services/{args.service}")


if __name__ == "__main__":
    main()
