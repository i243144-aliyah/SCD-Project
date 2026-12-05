"""Load and validate rubric YAML files."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

_rubrics: dict[str, dict[str, Any]] = {}

RUBRIC_DIR = Path("rubrics")


def load_rubrics(directory: Path | None = None) -> dict[str, dict[str, Any]]:
    rubric_path = directory or RUBRIC_DIR
    if not rubric_path.is_dir():
        logger.warning("Rubric directory not found: %s", rubric_path)
        return _rubrics
    for path in sorted(rubric_path.glob("*.yaml")):
        try:
            data: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and "dimension" in data:
                key = f"{data['dimension']}@v{data.get('version', 1)}"
                _rubrics[key] = data
                _rubrics[data["dimension"]] = data
        except (yaml.YAMLError, OSError):
            logger.exception("Failed to load rubric: %s", path)
    return _rubrics


def get_rubric(rubric_id: str) -> dict[str, Any] | None:
    if not _rubrics:
        load_rubrics()
    return _rubrics.get(rubric_id)
