"""Typed data models shared by providers, digest rendering, and the CLI."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse


def _default_domain(url: str) -> str:
    hostname = (urlparse(url).hostname or "").lower()
    return hostname.removeprefix("www.")


@dataclass(frozen=True, slots=True)
class SearchResult:
    """One ranked result returned by a search provider."""

    title: str
    url: str
    snippet: str
    domain: str = ""
    published_at: str | None = None
    language: str | None = None
    text: str | None = None

    def __post_init__(self) -> None:
        if not self.domain:
            object.__setattr__(self, "domain", _default_domain(self.url))

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "url": self.url,
            "snippet": self.snippet,
            "domain": self.domain,
            "published_at": self.published_at,
            "language": self.language,
        }


@dataclass(frozen=True, slots=True)
class FetchedDocument:
    """A source document with clean text ready for a research digest."""

    url: str
    title: str
    content: str
    snippet: str = ""
    domain: str = ""
    published_at: str | None = None
    author: str | None = None
    language: str | None = None
    source: str = ""
    content_source: str = "page"
    truncated: bool = False

    def __post_init__(self) -> None:
        if not self.domain:
            object.__setattr__(self, "domain", _default_domain(self.url))

    @property
    def word_count(self) -> int:
        return len(self.content.split())

    def to_dict(self, rank: int | None = None) -> dict[str, Any]:
        data: dict[str, Any] = {
            "title": self.title,
            "url": self.url,
            "domain": self.domain,
            "published_at": self.published_at,
            "author": self.author,
            "language": self.language,
            "word_count": self.word_count,
            "content_source": self.content_source,
            "truncated": self.truncated,
            "snippet": self.snippet,
            "content": self.content,
        }
        if rank is not None:
            data = {"rank": rank, **data}
        return data


@dataclass(frozen=True, slots=True)
class ResearchDigest:
    """An ordered set of documents collected for one research query."""

    query: str
    provider: str
    generated_at: str
    documents: tuple[FetchedDocument, ...]
    warnings: tuple[str, ...] = ()

    @property
    def source_count(self) -> int:
        return len(self.documents)

    @property
    def total_words(self) -> int:
        return sum(document.word_count for document in self.documents)

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "provider": self.provider,
            "generated_at": self.generated_at,
            "source_count": self.source_count,
            "total_words": self.total_words,
            "warnings": list(self.warnings),
            "documents": [
                document.to_dict(rank=rank)
                for rank, document in enumerate(self.documents, start=1)
            ],
        }
