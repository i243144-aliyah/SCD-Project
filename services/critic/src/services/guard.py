"""Input guardrails: validate and sanitise user input."""

from __future__ import annotations

from ideacommon.sanitiser import Sanitiser

_LENGTH_LIMITS: dict[str, tuple[int, int]] = {
    "idea": (10, 5000),
    "notes": (1, 2000),
    "answer": (1, 2000),
}

_sanitiser: Sanitiser | None = None


def _get_sanitiser() -> Sanitiser:
    global _sanitiser
    if _sanitiser is None:
        _sanitiser = Sanitiser()
    return _sanitiser


def guard_input(text: str, kind: str = "idea") -> tuple[bool, list[str], str]:
    reasons: list[str] = []
    min_len, max_len = _LENGTH_LIMITS.get(kind, (1, 5000))

    if len(text) < min_len:
        reasons.append(f"too_short: minimum {min_len} characters")
    if len(text) > max_len:
        reasons.append(f"too_long: maximum {max_len} characters")

    control_chars = sum(1 for c in text if ord(c) < 32 and c not in "\n\r\t")
    if control_chars > 0:
        reasons.append("control_characters")

    sanitiser = _get_sanitiser()
    sanitized, flags = sanitiser.clean(text, max_chars=max_len)

    if flags:
        reasons.extend(sorted(flags))

    allowed = len(reasons) == 0
    return allowed, reasons, sanitized


def sanitize_text(text: str, max_chars: int = 10_000) -> tuple[str, list[str]]:
    sanitiser = _get_sanitiser()
    sanitized, flags = sanitiser.clean(text, max_chars=max_chars)
    return sanitized, sorted(flags)
