"""Small, dependency-free HTML-to-text extraction.

The extractor favors readable prose over layout. It drops common chrome and
non-content elements (scripts, styles, navigation, footers, forms, and hidden
nodes), keeps block boundaries as paragraph breaks, and falls back to the first
``<h1>`` when a document has no ``<title>``.
"""

from __future__ import annotations

from dataclasses import dataclass
from html.parser import HTMLParser
import re

_SKIP_TAGS = frozenset(
    {
        "script",
        "style",
        "noscript",
        "template",
        "svg",
        "canvas",
        "iframe",
        "nav",
        "footer",
        "aside",
        "form",
        "button",
        "select",
        "textarea",
    }
)

_BLOCK_TAGS = frozenset(
    {
        "address",
        "article",
        "blockquote",
        "br",
        "dd",
        "div",
        "dl",
        "dt",
        "fieldset",
        "figcaption",
        "figure",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "hr",
        "li",
        "main",
        "ol",
        "p",
        "pre",
        "section",
        "table",
        "td",
        "th",
        "tr",
        "ul",
    }
)

_VOID_TAGS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)

_HORIZONTAL_WHITESPACE = re.compile(r"[ \t\r\f\v\u00a0]+")
_ANY_WHITESPACE = re.compile(r"\s+")


@dataclass(frozen=True, slots=True)
class ExtractedPage:
    """Title and cleaned paragraph text extracted from an HTML document."""

    title: str
    text: str
    word_count: int


def _is_hidden(attrs: list[tuple[str, str | None]]) -> bool:
    for name, value in attrs:
        lowered = name.lower()
        if lowered == "hidden":
            return True
        if lowered == "aria-hidden" and (value or "").strip().lower() == "true":
            return True
    return False


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_stack: list[str] = []
        self._in_title = False
        self._in_first_h1 = False
        self._first_h1_closed = False
        self._title_parts: list[str] = []
        self._h1_parts: list[str] = []
        self._chunks: list[str] = []

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        tag = tag.lower()
        if self._skip_stack:
            if tag not in _VOID_TAGS:
                self._skip_stack.append(tag)
            return

        if tag in _SKIP_TAGS or _is_hidden(attrs):
            if tag not in _VOID_TAGS:
                self._skip_stack.append(tag)
            return

        if tag == "title":
            self._in_title = True
            return
        if tag == "h1" and not self._first_h1_closed:
            self._in_first_h1 = True

        if tag in _BLOCK_TAGS:
            self._chunks.append("\n")

    def handle_startendtag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        tag = tag.lower()
        if self._skip_stack:
            return
        if tag in _BLOCK_TAGS:
            self._chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if self._skip_stack:
            # Unclosed optional tags (for example <li> or <p>) are common in
            # navigation markup. Close the nearest matching tag instead of
            # relying on perfectly balanced HTML.
            for index in range(len(self._skip_stack) - 1, -1, -1):
                if self._skip_stack[index] == tag:
                    del self._skip_stack[index:]
                    break
            return

        if tag == "title":
            self._in_title = False
            return
        if tag == "h1" and self._in_first_h1:
            self._in_first_h1 = False
            self._first_h1_closed = True

        if tag in _BLOCK_TAGS:
            self._chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_stack:
            return
        if self._in_title:
            self._title_parts.append(data)
            return

        self._chunks.append(data)
        if self._in_first_h1:
            self._h1_parts.append(data)

    def result(self) -> ExtractedPage:
        title = _ANY_WHITESPACE.sub(" ", "".join(self._title_parts)).strip()
        if not title:
            title = _ANY_WHITESPACE.sub(" ", "".join(self._h1_parts)).strip()

        raw_text = "".join(self._chunks)
        lines: list[str] = []
        for line in raw_text.split("\n"):
            cleaned = _HORIZONTAL_WHITESPACE.sub(" ", line).strip()
            if cleaned:
                lines.append(cleaned)
        # Page templates usually repeat the document title as the first <h1>.
        # The digest already prints the title as its section heading, so drop
        # the duplicate when it is the leading line of body text.
        if title and lines and lines[0] == title:
            lines.pop(0)

        text = "\n\n".join(lines)
        return ExtractedPage(title=title, text=text, word_count=len(text.split()))


def extract_html(html: str) -> ExtractedPage:
    """Extract a title and readable paragraphs from HTML using only the stdlib."""

    parser = _TextExtractor()
    parser.feed(html or "")
    parser.close()
    return parser.result()


def extract_title(html: str) -> str:
    """Return the document title, falling back to its first ``<h1>``."""

    return extract_html(html).title


def extract_text(html: str) -> str:
    """Return cleaned, paragraph-separated text from HTML."""

    return extract_html(html).text
