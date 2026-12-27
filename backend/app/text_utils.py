"""Small, dependency-free helpers for cleaning job-board HTML into readable text."""

from __future__ import annotations

import re
from html import unescape
from html.parser import HTMLParser


class _VisibleTextParser(HTMLParser):
    BLOCK_TAGS = {
        "address", "article", "br", "dd", "div", "dl", "dt", "figcaption",
        "h1", "h2", "h3", "h4", "h5", "h6", "hr", "li", "ol", "p",
        "section", "table", "tr", "ul",
    }
    HIDDEN_TAGS = {"script", "style", "svg", "noscript"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden_depth = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in self.HIDDEN_TAGS:
            self.hidden_depth += 1
        elif self.hidden_depth == 0 and tag in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.HIDDEN_TAGS and self.hidden_depth:
            self.hidden_depth -= 1
        elif self.hidden_depth == 0 and tag in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self.hidden_depth == 0:
            self.parts.append(data)


def clean_job_text(value: object, *, max_chars: int = 16000) -> str:
    """Decode HTML entities, strip markup/script content and keep readable spacing."""
    raw = unescape(str(value or ""))
    parser = _VisibleTextParser()
    try:
        parser.feed(raw)
        parser.close()
        text = "".join(parser.parts)
    except Exception:
        # A malformed fragment should not make a job disappear.
        text = re.sub(r"(?s)<[^>]*>", " ", raw)

    text = unescape(text).replace("\xa0", " ")
    text = re.sub(r"[\t\f\v ]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()[:max_chars]
