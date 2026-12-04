"""Validated verdict tuning parameters and their canonical digest."""

import hashlib
import json
from pathlib import Path
from typing import Annotated, Self

import yaml
from ideacommon.schemas import Confidence, Count, Goal, Percent, Score, Thresholds, Weights
from pydantic import BaseModel, ConfigDict, Field, PositiveInt, model_validator

DEFAULT_CONFIG = (Path(__file__).resolve().parents[1] / "../../config/verdict.yaml").resolve()


class ConfigModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Challenge(ConfigModel):
    score: Score
    cap: Score
    confidence: Confidence


class WhatIf(ConfigModel):
    step: Annotated[float, Field(ge=0.01, le=5)]
    max_delta: Score


class ConfidenceFormula(ConfigModel):
    mean: Confidence
    evidence: Confidence
    divisor: PositiveInt
    abstain_below: Confidence

    @model_validator(mode="after")
    def check_coefficients(self) -> Self:
        if abs(self.mean + self.evidence - 1) > 1e-9:
            raise ValueError("confidence coefficients must sum to 1")
        return self


class GateConfig(ConfigModel):
    min_sources: Count
    min_platforms: Count
    differentiation_for_duplicate: Score


class EngineVersions(ConfigModel):
    engine: str


class VerdictConfig(ConfigModel):
    weights: dict[Goal, Weights]
    thresholds: Thresholds
    challenge: Challenge
    sensitivity_pct: Percent
    what_if: WhatIf
    confidence: ConfidenceFormula
    gates: GateConfig
    versions: EngineVersions

    @model_validator(mode="after")
    def check_presets(self) -> Self:
        if self.weights.keys() != set(Goal):
            raise ValueError("all goal weights are required")
        return self

    @property
    def config_hash(self) -> str:
        canonical = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()


class ConfigResponse(BaseModel):
    config: VerdictConfig
    config_hash: str


def load_config(path: Path | None = None) -> VerdictConfig:
    if path is None:
        # The runtime image copies the same source file beside the service working directory.
        bundled = Path(__file__).resolve().parents[1] / "config" / "verdict.yaml"
        path = bundled if bundled.is_file() else DEFAULT_CONFIG
    return VerdictConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
