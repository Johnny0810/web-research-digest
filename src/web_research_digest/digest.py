"""Build and render structured research digests in Markdown and JSON."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
import json
import re
from typing import Any

from .models import FetchedDocument, ResearchDigest, SearchResult
from .providers import ProviderError, SearchProvider

_SPACE = re.compile(r"\s+")


def utc_now_iso() -> str:
    """Return the current UTC time as a compact RFC 3339 timestamp."""

    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _one_line(text: str) -> str:
    return _SPACE.sub(" ", text).strip()


def _escape_link_text(text: str) -> str:
    return _one_line(text).replace("[", r"\[").replace("]", r"\]")


def _enrich(
    document: FetchedDocument, result: SearchResult, provider_name: str
) -> FetchedDocument:
    return replace(
        document,
        title=document.title or result.title or result.url,
        snippet=document.snippet or result.snippet,
        domain=document.domain or result.domain,
        published_at=document.published_at or result.published_at,
        language=document.language or result.language,
        source=document.source or provider_name,
    )


def build_digest(
    provider: SearchProvider,
    query: str,
    max_results: int = 5,
    max_characters: int = 6000,
    generated_at: str | None = None,
) -> ResearchDigest:
    """Search with ``provider``, fetch each page, and return a digest.

    If fetching an individual page fails, the search snippet is used as a
    labeled fallback instead of aborting the whole digest.
    """

    if not query or not query.strip():
        raise ValueError("query must not be empty")
    cleaned_query = query.strip()
    results = provider.search(cleaned_query, max_results=max_results)
    documents: list[FetchedDocument] = []
    warnings: list[str] = []

    for result in results[: max(1, int(max_results))]:
        try:
            document = provider.fetch(result.url, max_characters=max_characters)
            document = _enrich(document, result, provider.name)
        except (ProviderError, ValueError) as exc:
            warnings.append(
                f"{result.url}: fetch failed, used search snippet ({_one_line(str(exc))})"
            )
            document = FetchedDocument(
                url=result.url,
                title=result.title or result.url,
                content=result.snippet or "No preview text was available.",
                snippet=result.snippet,
                domain=result.domain,
                published_at=result.published_at,
                language=result.language,
                source=provider.name,
                content_source="snippet",
            )
        documents.append(document)

    return ResearchDigest(
        query=cleaned_query,
        provider=provider.name,
        generated_at=generated_at or utc_now_iso(),
        documents=tuple(documents),
        warnings=tuple(warnings),
    )


def render_markdown(digest: ResearchDigest) -> str:
    """Render a digest as a skimmable Markdown document with source citations."""

    lines: list[str] = [
        f"# Research Digest: {_one_line(digest.query)}",
        "",
        f"- **Provider:** `{digest.provider}`",
        f"- **Generated (UTC):** {digest.generated_at}",
        f"- **Sources:** {digest.source_count}",
        f"- **Total words:** {digest.total_words}",
        "",
    ]

    if not digest.documents:
        lines.extend(
            [
                "No sources were returned for this query.",
                "",
            ]
        )
        return "\n".join(lines)

    lines.extend(["## Overview", ""])
    for index, document in enumerate(digest.documents, start=1):
        title = _escape_link_text(document.title or document.url)
        detail = f"{document.word_count} words"
        if document.content_source == "snippet":
            detail += " — snippet fallback"
        lines.append(f"{index}. [{title}]({document.url}) — {detail}")
    lines.append("")

    if digest.warnings:
        lines.extend(["## Warnings", ""])
        lines.extend(f"- {_one_line(warning)}" for warning in digest.warnings)
        lines.append("")

    for index, document in enumerate(digest.documents, start=1):
        lines.extend([f"## {index}. {_one_line(document.title or document.url)}", ""])
        lines.append(f"- **URL:** <{document.url}>")
        if document.domain:
            lines.append(f"- **Domain:** {document.domain}")
        if document.published_at:
            lines.append(f"- **Published:** {document.published_at}")
        if document.author:
            lines.append(f"- **Author:** {_one_line(document.author)}")
        if document.language:
            lines.append(f"- **Language:** {document.language}")
        content_label = (
            "search snippet (page fetch unavailable)"
            if document.content_source == "snippet"
            else "page text"
        )
        truncated = " (truncated)" if document.truncated else ""
        lines.append(
            f"- **Words:** {document.word_count} — {content_label}{truncated}"
        )
        lines.append("")

        if (
            document.snippet
            and document.content_source == "page"
            and _one_line(document.snippet) not in _one_line(document.content)
        ):
            lines.extend([f"> **Excerpt:** {_one_line(document.snippet)}", ""])

        lines.extend([document.content.strip(), ""])

    return "\n".join(lines).rstrip() + "\n"


def render_json(digest: ResearchDigest) -> str:
    """Render a digest as stable, pretty-printed UTF-8 JSON."""

    return json.dumps(digest.to_dict(), indent=2, ensure_ascii=False) + "\n"


def search_results_to_dict(
    query: str, provider_name: str, results: list[SearchResult]
) -> dict[str, Any]:
    return {
        "query": query,
        "provider": provider_name,
        "result_count": len(results),
        "results": [
            {"rank": index, **result.to_dict()}
            for index, result in enumerate(results, start=1)
        ],
    }


def render_search_markdown(
    query: str, provider_name: str, results: list[SearchResult]
) -> str:
    """Render a plain ranked search listing (without fetching pages)."""

    lines: list[str] = [
        f"# Search Results: {_one_line(query)}",
        "",
        f"- **Provider:** `{provider_name}`",
        f"- **Results:** {len(results)}",
        "",
    ]
    if not results:
        lines.extend(["No results were returned for this query.", ""])
        return "\n".join(lines)

    for index, result in enumerate(results, start=1):
        lines.extend(
            [
                f"## {index}. {_one_line(result.title or result.url)}",
                "",
                f"- **URL:** <{result.url}>",
            ]
        )
        if result.domain:
            lines.append(f"- **Domain:** {result.domain}")
        if result.published_at:
            lines.append(f"- **Published:** {result.published_at}")
        lines.append("")
        if result.snippet:
            lines.extend([result.snippet.strip(), ""])

    return "\n".join(lines).rstrip() + "\n"


def render_search_json(
    query: str, provider_name: str, results: list[SearchResult]
) -> str:
    return (
        json.dumps(
            search_results_to_dict(query, provider_name, results),
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )
