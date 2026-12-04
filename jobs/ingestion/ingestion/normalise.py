"""Deterministic extraction and stable KB identifiers."""

import hashlib
import re
from collections.abc import Iterator
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from ideacommon.scouts import ItemKind

TRACKING = {"fbclid", "gclid", "dclid", "msclkid", "mc_cid", "mc_eid", "_hsenc", "_hsmi"}
COMPLAINT = re.compile(
    r"\b(?:i wish|annoying|frustrating|looking for|alternative to|doesn['’]t support)\b",
    re.IGNORECASE,
)
SENTENCE = re.compile(r"(?<=[.!?])\s+")


def canonical_url(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme not in {"https", "http"} or not parts.hostname or parts.username is not None:
        raise ValueError("Expected a public HTTP URL without credentials")
    host = parts.hostname.lower()
    if ":" in host:
        host = f"[{host}]"
    if parts.port is not None and (parts.scheme, parts.port) not in {("http", 80), ("https", 443)}:
        host = f"{host}:{parts.port}"
    query = urlencode(
        [
            (key, value)
            for key, value in parse_qsl(parts.query, keep_blank_values=True)
            if not key.lower().startswith("utm_") and key.lower() not in TRACKING
        ]
    )
    return urlunsplit((parts.scheme, host, parts.path or "/", query, ""))


def card_id(url: str) -> str:
    return f"card_{hashlib.sha1(url.encode()).hexdigest()[:8]}"


def clean(text: str) -> str:
    return " ".join(text.replace("\x00", "").split())


def extract_fields(text: str, title: str) -> tuple[str, str | None, str | None]:
    sentences = SENTENCE.split(text) if text else []
    problem = next((sentence for sentence in sentences if COMPLAINT.search(sentence)), None)
    customer_match = re.search(
        r"\b(?:built|designed|intended) for ([^.!?;]{1,100})", text, re.IGNORECASE
    )
    customer = customer_match[1].strip() if customer_match else None
    return sentences[0] if sentences else title, problem, customer


def chunk_words(text: str) -> Iterator[str]:
    words = text.split()
    for offset in range(0, len(words), 100):
        yield " ".join(words[offset : offset + 120])
        if offset + 120 >= len(words):
            break


def classify(text: str, fallback: ItemKind) -> ItemKind:
    return "complaint" if COMPLAINT.search(text) else fallback


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()
