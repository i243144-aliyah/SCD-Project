"""Shared input sanitiser — single source of truth for injection patterns."""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from unicodedata import category

import yaml

from .metrics import injections_blocked_total

ROLE_TOKEN = re.compile(
    r"<\|(?:im_start|im_end|system|assistant|user)\|>", re.IGNORECASE,
)
HIDDEN_TAGS = {"script", "style", "template"}


class _PlainText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.chunks: list[str] = []
        self.hidden: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in HIDDEN_TAGS:
            self.hidden.append(tag)
        elif tag in {"br", "p", "div", "li", "section"} and not self.hidden:
            self.chunks.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()
        if tag in {"p", "div", "li", "section"} and not self.hidden:
            self.chunks.append(" ")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.chunks.append(data)


def load_patterns(path: Path | None = None) -> dict[str, str]:
    candidates = [
        path,
        Path("/etc/tool-layer/injection_patterns.yaml"),
        Path("config/injection_patterns.yaml"),
    ]
    for candidate in candidates:
        if candidate is not None and candidate.is_file():
            raw: Any = yaml.safe_load(candidate.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return {str(k): str(v) for k, v in raw.items()}
    return {}


class Sanitiser:
    def __init__(self, patterns: dict[str, str] | None = None) -> None:
        if patterns is None:
            patterns = load_patterns()
        self.patterns = {
            name: re.compile(pattern, re.IGNORECASE)
            for name, pattern in patterns.items()
        }

    def clean(self, value: str, max_chars: int = 10_000) -> tuple[str, set[str]]:
        parser = _PlainText()
        parser.feed(
            ROLE_TOKEN.sub(lambda m: html.escape(m[0]), value),
        )
        parser.close()
        text = "".join(
            char
            if category(char) not in {"Cc", "Cf"} or char in "\n\r"
            else " " if char.isspace() else ""
            for char in "".join(parser.chunks).replace("\r\n", "\n").replace("\r", "\n")
        )
        cleaned = " ".join(text.split())
        flags = {
            name
            for name, pattern in self.patterns.items()
            if pattern.search(text) or pattern.search(cleaned)
        }
        if flags:
            injections_blocked_total.inc()
            cleaned = ROLE_TOKEN.sub(
                lambda m: m[0].replace("<", "\u2039").replace(">", "\u203a"),
                cleaned,
            )
            marker = "[untrusted instruction] "
            end = " [/untrusted instruction]"
            return (
                marker + cleaned[: max(0, max_chars - len(marker) - len(end))] + end,
                flags,
            )
        return cleaned[:max_chars], flags
