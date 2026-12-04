"""Turn untrusted public text into bounded plain text."""

import html
import re
from html.parser import HTMLParser
from unicodedata import category

from ideacommon.metrics import injections_blocked_total

ROLE_TOKEN = re.compile(r"<\|(?:im_start|im_end|system|assistant|user)\|>", re.IGNORECASE)
HIDDEN_TAGS = {"script", "style", "template"}


class PlainText(HTMLParser):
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


class Sanitiser:
    def __init__(self, patterns: dict[str, str]) -> None:
        self.patterns = {name: re.compile(pattern, re.IGNORECASE) for name, pattern in patterns.items()}

    def clean(self, value: str, max_chars: int) -> tuple[str, set[str]]:
        parser = PlainText()
        # Preserve model token spellings as text so the pattern check runs after HTML removal.
        parser.feed(ROLE_TOKEN.sub(lambda match: html.escape(match[0]), value))
        parser.close()
        text = "".join(
            char if category(char) not in {"Cc", "Cf"} or char in "\n\r"
            else " " if char.isspace() else ""
            for char in "".join(parser.chunks).replace("\r\n", "\n").replace("\r", "\n")
        )
        cleaned = " ".join(text.split())
        # Inspect line starts before collapsing them, then check the collapsed form too.
        flags = {name for name, pattern in self.patterns.items()
                 if pattern.search(text) or pattern.search(cleaned)}
        if flags:
            injections_blocked_total.inc()
            cleaned = ROLE_TOKEN.sub(lambda match: match[0].replace("<", "‹").replace(">", "›"), cleaned)
            marker = "[untrusted instruction] "
            end = " [/untrusted instruction]"
            return marker + cleaned[:max(0, max_chars - len(marker) - len(end))] + end, flags
        return cleaned[:max_chars], flags
