"""Critic guard routes: input validation and sanitisation."""

from __future__ import annotations

from fastapi import APIRouter

from ..schemas import (
    GuardInputRequest,
    GuardInputResponse,
    SanitizeRequest,
    SanitizeResponse,
)
from ..services.guard import guard_input, sanitize_text

router = APIRouter(tags=["critic"])


@router.post("/guard/input")
async def guard_input_endpoint(req: GuardInputRequest) -> GuardInputResponse:
    allowed, reasons, sanitized = guard_input(req.text, req.kind)
    return GuardInputResponse(allowed=allowed, reasons=reasons, sanitized=sanitized)


@router.post("/guard/sanitize")
async def sanitize_endpoint(req: SanitizeRequest) -> SanitizeResponse:
    sanitized, flags = sanitize_text(req.text)
    return SanitizeResponse(sanitized=sanitized, flags=flags)
