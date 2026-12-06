"""Analyst service routes: /niches, /gaps, /classify, /refresh."""

from __future__ import annotations

import time
from typing import Any

import yaml
from fastapi import APIRouter, HTTPException, Path
from ideacommon.config import Settings

from ..repositories.niches import (
    get_card_embeddings,
    get_niche,
    get_niche_stats,
    list_gaps,
    list_niches,
    upsert_gaps,
    upsert_niche_labels,
)
from ..schemas import ClassifyRequest, ClassifyResponse, GapOut, NicheOut, RefreshResponse
from ..services.gaps import detect_gaps
from ..services.trends import compute_slopes


def _load_config() -> dict[str, Any]:
    import pathlib
    cfg_path = pathlib.Path(__file__).parents[4] / "config" / "niches.yaml"
    if cfg_path.exists():
        with open(cfg_path) as f:
            return yaml.safe_load(f) or {}
    return {}


def make_router(settings: Settings) -> APIRouter:
    router = APIRouter(prefix="/niches", tags=["niches"])
    db_url = settings.database_url.get_secret_value() if settings.database_url else None

    def _db() -> str:
        if not db_url:
            raise HTTPException(503, detail="database unavailable")
        return db_url

    @router.get("", response_model=list[NicheOut])
    async def get_niches() -> list[NicheOut]:
        rows = await list_niches(_db())
        return [NicheOut(**r) for r in rows]

    @router.get("/gaps", response_model=list[GapOut])
    async def get_gaps() -> list[GapOut]:
        rows = await list_gaps(_db())
        return [GapOut(**r) for r in rows]

    @router.get("/{niche_id}", response_model=NicheOut)
    async def get_niche_by_id(niche_id: str = Path(...)) -> NicheOut:
        row = await get_niche(_db(), niche_id)
        if row is None:
            raise HTTPException(404, detail="niche not found")
        return NicheOut(**row)

    @router.post("/classify", response_model=ClassifyResponse)
    async def classify_text(req: ClassifyRequest) -> ClassifyResponse:
        """Classify a text snippet into the closest niche using embedding cosine sim."""
        niches = await list_niches(_db())
        if not niches:
            return ClassifyResponse(niche_id=None, niche_name=None, confidence=0.0)

        try:
            import numpy as np  # type: ignore[import-not-found]
            from sentence_transformers import SentenceTransformer  # type: ignore[import-not-found]
        except ImportError:
            raise HTTPException(503, detail="embedding model not available")

        model = SentenceTransformer("BAAI/bge-small-en-v1.5")
        query_emb = model.encode([req.text])[0]

        # Compare against niche name embeddings
        niche_names = [n["name"] for n in niches]
        niche_embs = model.encode(niche_names)

        sims = [
            float(
                np.dot(query_emb, ne)
                / (np.linalg.norm(query_emb) * np.linalg.norm(ne) + 1e-9)
            )
            for ne in niche_embs
        ]
        best_idx = int(np.argmax(sims))
        return ClassifyResponse(
            niche_id=niches[best_idx]["id"],
            niche_name=niches[best_idx]["name"],
            confidence=round(sims[best_idx], 4),
            trend_growth=float(niches[best_idx].get("trend_slope") or 0.0),
        )

    @router.post("/refresh", response_model=RefreshResponse)
    async def refresh_niches() -> RefreshResponse:
        """Recompute trend labels, top terms, and gaps from current KB data."""
        t0 = time.perf_counter()
        cfg = _load_config()
        trends_cfg = cfg.get("trends", {})
        gaps_cfg = cfg.get("gaps", {})

        stats = await get_niche_stats(_db())
        slopes = compute_slopes(
            stats,
            min_months=trends_cfg.get("min_months", 3),
            rising_threshold=trends_cfg.get("rising_threshold", 0.5),
            saturated_threshold=trends_cfg.get("saturated_threshold", -0.3),
        )

        card_rows = await get_card_embeddings(_db())
        gaps = detect_gaps(
            card_rows,
            gap_threshold=gaps_cfg.get("gap_threshold", 0.55),
            min_cards=gaps_cfg.get("min_cards", 2),
        )

        # Build update list
        updates = []
        all_niches = await list_niches(_db())
        for niche in all_niches:
            nid = niche["id"]
            slope_data = slopes.get(nid, {"slope": 0.0, "label": "flat"})
            updates.append({
                "id": nid,
                "trend_label": slope_data["label"],
                "top_terms": niche.get("top_terms") or [],
            })

        niches_updated = await upsert_niche_labels(_db(), updates)
        gaps_found = await upsert_gaps(_db(), gaps)

        duration_ms = (time.perf_counter() - t0) * 1000
        return RefreshResponse(
            niches_updated=niches_updated,
            gaps_found=gaps_found,
            duration_ms=round(duration_ms, 1),
        )

    return router
