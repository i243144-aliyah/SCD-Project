"""Compute deterministic features for an idea."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import httpx
import yaml

from ..schemas import EvidenceCandidate, FeaturesRequest, FeaturesResponse

logger = logging.getLogger(__name__)


def _load_yaml(name: str) -> Any:
    for directory in [Path("/etc/validators"), Path("config")]:
        path = directory / name
        if path.is_file():
            return yaml.safe_load(path.read_text(encoding="utf-8"))
    return {}


def _load_effort_table() -> dict[str, float]:
    raw = _load_yaml("effort_table.yaml")
    if isinstance(raw, dict):
        return {str(k): float(v) for k, v in raw.items()}
    return {}


def _load_skills_lexicon() -> dict[str, list[str]]:
    raw = _load_yaml("skills_lexicon.yaml")
    if isinstance(raw, dict):
        return {
            str(k): [str(s) for s in v]
            for k, v in raw.items()
            if isinstance(v, list)
        }
    return {}


def _load_risk_lexicon() -> dict[str, list[str]]:
    raw = _load_yaml("risk_lexicon.yaml")
    if isinstance(raw, dict):
        return {
            str(k): [str(s) for s in v]
            for k, v in raw.items()
            if isinstance(v, list)
        }
    return {}


_KEYWORD_MAP: dict[str, list[str]] = {
    "auth": ["auth", "login", "signup", "register", "password", "oauth", "jwt"],
    "crud": ["crud", "create", "read", "update", "delete", "database", "store"],
    "payments": ["payment", "stripe", "paypal", "checkout", "billing", "subscription"],
    "ml_model": ["machine learning", "ml", "model", "predict", "train", "neural", "ai"],
    "scraping": ["scrape", "scraping", "crawl", "crawling", "web scraping"],
    "realtime": ["realtime", "real-time", "websocket", "live", "streaming"],
    "mobile_app": ["mobile", "ios", "android", "app store", "react native", "flutter"],
    "admin_dashboard": ["admin", "dashboard", "monitoring"],
    "api_integration": ["api", "integration", "third-party", "external service"],
    "search": ["search", "filter", "query", "elasticsearch", "full-text"],
    "notifications": ["notification", "email", "push", "alert", "remind"],
    "analytics": ["analytics", "metrics", "tracking", "usage", "insights"],
    "file_upload": ["upload", "file", "image", "document", "storage"],
    "chat": ["chat", "messaging", "conversation", "inbox"],
}


def _detect_features(text: str, effort_table: dict[str, float]) -> list[str]:
    text_lower = text.lower()
    detected: list[str] = []
    for feature, keywords in _KEYWORD_MAP.items():
        if feature in effort_table:
            for kw in keywords:
                if kw in text_lower:
                    detected.append(feature)
                    break
    return detected


def _compute_skill_overlap(
    profile_skills: list[str], lexicon: dict[str, list[str]],
) -> float:
    if not profile_skills:
        return 0.0
    profile_lower = {s.lower() for s in profile_skills}
    all_skills: set[str] = set()
    for terms in lexicon.values():
        all_skills.update(t.lower() for t in terms)
    if not all_skills:
        return 0.0
    matched = len(profile_lower & all_skills)
    return min(1.0, matched / max(1, len(all_skills) * 0.1))


def _count_risk_keywords(text: str, lexicon: dict[str, list[str]]) -> int:
    text_lower = text.lower()
    count = 0
    for terms in lexicon.values():
        for term in terms:
            if term.lower() in text_lower:
                count += 1
    return count


async def compute_features(
    req: FeaturesRequest,
    kb_url: str | None,
    analyst_url: str | None,
    http: httpx.AsyncClient,
) -> FeaturesResponse:
    effort_table = _load_effort_table()
    skills_lexicon = _load_skills_lexicon()
    risk_lexicon = _load_risk_lexicon()

    text = f"{req.idea.title} {req.idea.text}"
    detected = _detect_features(text, effort_table)
    base_hours = sum(effort_table.get(f, 10.0) for f in detected) or 20.0
    available_hours = (
        req.profile.hours_per_week * req.profile.weeks_available * req.profile.team_size
    )
    skill_overlap = _compute_skill_overlap(req.profile.skills, skills_lexicon)
    risk_hits = _count_risk_keywords(text, risk_lexicon)

    evidence_by_dim: dict[str, list[EvidenceCandidate]] = {}
    all_sources: set[str] = set()
    all_platforms: set[str] = set()
    niche_label = "unknown"
    trend_growth = 0.0
    competitor_count = 0
    max_similarity = 0.0

    if kb_url:
        queries: dict[str, str] = {
            "demand_pain": f"problem pain point {req.idea.text[:200]}",
            "competition": f"competitor product similar to {req.idea.title or req.idea.text[:100]}",
            "differentiation": f"features unique about {req.idea.title or req.idea.text[:100]}",
            "risk": f"risk regulatory legal {req.idea.text[:200]}",
        }
        for dim, query in queries.items():
            try:
                resp = await http.get(
                    f"{kb_url.rstrip('/')}/search",
                    params={"q": query, "limit": "10"},
                    timeout=10.0,
                )
                if resp.status_code == 200:
                    results = resp.json()
                    cards: list[dict[str, Any]] = (
                        results if isinstance(results, list) else results.get("results", [])
                    )
                    candidates: list[EvidenceCandidate] = []
                    for card in cards:
                        eid = str(card.get("id", ""))
                        candidates.append(EvidenceCandidate(
                            id=eid,
                            text=str(card.get("text", card.get("summary", ""))),
                            source=str(card.get("source", "")),
                            url=str(card.get("url", "")),
                            score=float(card.get("score", 0.0)),
                        ))
                        all_sources.add(card.get("url", eid))
                        src = card.get("source")
                        if src:
                            all_platforms.add(str(src))
                    evidence_by_dim[dim] = candidates
                    if dim == "competition":
                        competitor_count = len(candidates)
                        if candidates:
                            max_similarity = max(c.score for c in candidates)
            except (httpx.HTTPError, ValueError, KeyError):
                logger.warning("KB search failed for dimension %s", dim)

    if analyst_url:
        try:
            resp = await http.post(
                f"{analyst_url.rstrip('/')}/niches/classify",
                json={"text": req.idea.text[:500]},
                timeout=10.0,
            )
            if resp.status_code == 200:
                data: dict[str, Any] = resp.json()
                niche_label = str(data.get("niche_name") or "unknown")
                trend_growth = float(data.get("trend_growth", 0.0))
        except (httpx.HTTPError, ValueError, KeyError):
            logger.warning("Analyst classify failed")

    return FeaturesResponse(
        n_sources=len(all_sources),
        n_platforms=len(all_platforms),
        complaint_count=0,
        trend_growth=trend_growth,
        niche_label=niche_label,
        competitor_count=competitor_count,
        max_similarity=max_similarity,
        competitor_strength=0.0,
        skill_overlap=skill_overlap,
        available_hours=available_hours,
        base_hours=base_hours,
        risk_keyword_hits=risk_hits,
        evidence=evidence_by_dim,
    )
