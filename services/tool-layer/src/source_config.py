"""Load validated connector and sanitiser configuration."""

from pathlib import Path
from typing import Annotated

import yaml
from pydantic import BaseModel, ConfigDict, Field, PositiveInt, TypeAdapter

SERVICE_ROOT = Path(__file__).resolve().parents[1]


class SourcePolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool
    base_url: str
    allowed_hosts: Annotated[list[str], Field(min_length=1)]
    rate_limit_per_min: PositiveInt
    authenticated_rate_limit_per_min: PositiveInt | None = None
    burst: PositiveInt
    timeout_s: Annotated[float, Field(gt=0, le=30)]
    cache_ttl_s: PositiveInt
    max_page_bytes: Annotated[int, Field(ge=1, le=2_097_152)]
    requires_key: bool


def read_yaml(name: str) -> object:
    mounted = Path("/etc/tool-layer")
    for directory in (mounted, SERVICE_ROOT / "config", SERVICE_ROOT / "../../config"):
        path = directory / name
        if path.is_file():
            return yaml.safe_load(path.read_text(encoding="utf-8"))
    raise ValueError(f"Missing Tool Layer configuration: {name}")


def load_sources() -> dict[str, SourcePolicy]:
    return TypeAdapter(dict[str, SourcePolicy]).validate_python(read_yaml("sources.yaml"))


def load_patterns() -> dict[str, str]:
    return TypeAdapter(dict[str, str]).validate_python(read_yaml("injection_patterns.yaml"))
