"""Search providers for web-research-digest.

Two providers ship with the package:

* ``DemoProvider`` searches a tiny deterministic local corpus, so the CLI and
  tests work offline without credentials.
* ``EpochalProvider`` calls the Epochal Live Search and Fetch APIs using only
  ``urllib.request`` from the Python standard library.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
import json
import os
import re
import textwrap
from typing import Any
import urllib.error
from urllib.parse import urlparse
import urllib.request

from .html_extract import ExtractedPage, extract_html
from .models import FetchedDocument, SearchResult

USER_AGENT = "web-research-digest/0.1.0"
DEFAULT_EPOCHAL_BASE_URL = "https://api.epochal.com"
MAX_EPOCHAL_RESULTS = 20
MAX_EPOCHAL_CHARACTERS = 1_000_000


class ProviderError(RuntimeError):
    """Base error for provider configuration, transport, and response failures."""


class ProviderConfigurationError(ProviderError):
    """Raised when a provider is missing required configuration such as an API key."""


class ProviderHTTPError(ProviderError):
    """Raised when an upstream provider responds with a non-success HTTP status."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class ProviderResponseError(ProviderError):
    """Raised when a provider response is malformed or reports a page error."""


class SearchProvider(ABC):
    """Common interface implemented by search providers."""

    name: str = "base"

    @abstractmethod
    def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        """Return ranked search results for ``query``."""

    @abstractmethod
    def fetch(self, url: str, max_characters: int = 6000) -> FetchedDocument:
        """Fetch and extract one page for inclusion in a digest."""


@dataclass(frozen=True, slots=True)
class _DemoPage:
    url: str
    domain: str
    published_at: str
    language: str
    snippet: str
    html: str

    def extracted(self) -> ExtractedPage:
        return extract_html(self.html)


def _html_document(title: str, body: str) -> str:
    """Build a small article page with realistic site chrome around its prose."""

    return textwrap.dedent(
        f"""\
        <!doctype html>
        <html lang="en">
        <head>
          <meta charset="utf-8">
          <title>{title}</title>
          <style>body {{ font-family: sans-serif; }}</style>
          <script>window.__analytics = "ignored";</script>
        </head>
        <body>
          <nav>
            <ul>
              <li><a href="/">Home</a>
              <li><a href="/archive">Archive</a>
            </ul>
          </nav>
          <main>
            <article>
              <h1>{title}</h1>
              {body}
            </article>
          </main>
          <footer>Demo corpus footer. This boilerplate should not appear in extracted text.</footer>
        </body>
        </html>
        """
    )


def _build_demo_pages() -> tuple[_DemoPage, ...]:
    articles = [
        (
            "Local-First Research Workflows for Small Teams",
            "https://example.org/notes/local-first-research",
            "example.org",
            "2026-09-14T08:30:00Z",
            "Local-first research keeps notes, sources, and digests on the machine where they were collected. It works well for small teams that want searchable references without maintaining a hosted database.",
            """<p>Local-first research puts the working set on your own machine: saved pages, extracted text, and the final digest. The main benefit is not isolation for its own sake. It is that the notes remain readable with ordinary tools and remain useful when a network service is unavailable.</p>
            <p>A practical workflow has three steps. First, define a narrow question and record it verbatim. Second, collect a handful of primary sources and keep their canonical URLs. Third, write a digest that separates quotations from your own synthesis. Each source should carry a stable citation number so later readers can retrace the path.</p>
            <p>Plain Markdown and JSON are good interchange formats because they diff cleanly in version control. A command-line tool can generate both from the same in-memory documents, which avoids format drift between the human-readable digest and the machine-readable export.</p>""",
        ),
        (
            "Extracting Readable Text with Python's Standard Library",
            "https://example.org/guides/python-stdlib-web-extraction",
            "example.org",
            "2026-09-22T11:00:00Z",
            "Python's html.parser is enough for a small HTML-to-text extractor. Dropping scripts, styles, and navigation while preserving block boundaries produces clean paragraphs without adding dependencies.",
            """<p>Not every extraction task needs a browser engine or a large parsing dependency. Python's <code>html.parser</code> tokenizes start tags, end tags, and text with configurable entity decoding. For prose-heavy pages, a small state machine can ignore script, style, navigation, footer, and hidden content while keeping paragraph boundaries intact.</p>
            <p>Two details matter more than exotic heuristics. First, normalize horizontal whitespace inside each line so indentation in the source HTML does not leak into the output. Second, treat block-level tags such as paragraph, list item, and heading as paragraph boundaries. Text inside inline tags such as emphasis or links can stay on the same line.</p>
            <p>The resulting paragraphs are predictable and easy to test. Malformed markup still needs care: optional closing tags are common, so a skip stack should close the nearest matching tag rather than assuming perfectly balanced HTML.</p>""",
        ),
        (
            "Designing Compact Context for AI Research Agents",
            "https://example.org/notes/ai-agent-context-budget",
            "example.org",
            "2026-10-03T15:45:00Z",
            "AI research agents waste context on duplicated boilerplate. Compact digests with source citations, word counts, and clipped page text give an agent more signal per token.",
            """<p>An AI agent pays for context on every turn. Sending raw HTML is expensive and noisy because most of the bytes are layout, scripts, and repeated navigation. A better pipeline searches for candidate pages, fetches clean text, truncates unusually long pages, and emits one structured digest with stable source numbers.</p>
            <p>Word counts are a simple planning signal. They tell the agent whether a source is a short reference worth reading whole or a long report that should be summarized in smaller passes. Citations should include a canonical URL and the publication date when one is known, because both are needed to judge freshness and authority.</p>
            <p>It is useful to expose the same digest as Markdown and JSON. Markdown is ideal for a human reviewer browsing a pull request, while JSON lets an agent or test harness inspect individual fields without parsing prose.</p>""",
        ),
        (
            "What Makes a Command-Line Tool Reproducible?",
            "https://example.org/notes/reproducible-command-line-tools",
            "example.org",
            "2026-10-18T09:20:00Z",
            "A reproducible CLI has deterministic offline examples, explicit exit codes, and outputs that can be recreated from documented inputs. Standard-library dependencies make long-term use easier.",
            """<p>Reproducibility starts with a predictable default. If an example runs without a network connection and produces the same output on every run, readers can verify it immediately. A built-in demo provider is therefore more than a toy: it doubles as executable documentation and a baseline for regression tests.</p>
            <p>Good command-line tools also make failure legible. Configuration errors such as a missing API key should return a clear message and a distinct non-zero exit code. Upstream HTTP errors should name the status code and explain whether retrying makes sense. Output should go to standard output, while diagnostics go to standard error.</p>
            <p>Finally, keep the dependency surface small. A tool built on the Python standard library installs quickly, audits easily, and is less likely to break because of an unrelated transitive package update.</p>""",
        ),
        (
            "Writing Research Digests That People Actually Read",
            "https://example.org/guides/markdown-research-digests",
            "example.org",
            "2026-11-02T13:10:00Z",
            "A useful research digest opens with scope and source counts, then presents each source with a citation, metadata, word count, and clean excerpt. Markdown headings make the result easy to skim.",
            """<p>A research digest should answer three questions quickly: what was asked, which sources were collected, and how much text each source contributes. A compact header with the query, provider, generation time, source count, and total word count gives readers that orientation before the long text begins.</p>
            <p>In the per-source sections, put metadata before the excerpt. The title, URL, domain, publication date, and word count are cheap to scan and help a reader decide whether to continue. Keep the original text intact rather than paraphrasing it inside the exporter; synthesis belongs in a separate editorial layer.</p>
            <p>When a page cannot be fetched, fall back to the search snippet and label it clearly. A visible warning is better than silently presenting a two-line preview as if it were the full article.</p>""",
        ),
        (
            "Citation Practices for Automated Research Notes",
            "https://example.net/notes/source-citations",
            "example.net",
            "2026-11-19T17:05:00Z",
            "Stable numbered citations connect claims to sources in automated notes. Store the URL, title, access date, and quoted passage so a reviewer can verify each reference later.",
            """<p>Numbered citations work best when the numbering is assigned once, in source order, and reused everywhere in the document. An overview list gives readers the complete map, while each detailed section repeats the canonical URL next to the extracted text.</p>
            <p>Automated notes should preserve provenance. Record whether the text came from the fetched page or only from a search snippet, and note when a response was truncated. These small labels prevent a reviewer from mistaking a partial excerpt for a complete source.</p>
            <p>Citations are not a substitute for judgment. They make checking cheap, but the research question still needs to be narrow enough that a short list of sources can meaningfully address it.</p>""",
        ),
    ]
    pages: list[_DemoPage] = []
    for title, url, domain, published_at, snippet, body in articles:
        pages.append(
            _DemoPage(
                url=url,
                domain=domain,
                published_at=published_at,
                language="en",
                snippet=snippet,
                html=_html_document(title, body),
            )
        )
    return tuple(pages)


_DEMO_PAGES = _build_demo_pages()
_DEMO_INDEX = tuple((page, page.extracted()) for page in _DEMO_PAGES)
_DEMO_BY_URL = {page.url: page for page in _DEMO_PAGES}
_DEMO_STOPWORDS = frozenset(
    {"a", "an", "and", "are", "for", "how", "in", "is", "of", "on", "the", "to", "what", "with"}
)
_WHITESPACE = re.compile(r"\s+")


def _strip_duplicate_markdown_heading(content: str, title: str) -> str:
    """Drop a leading ``# Title`` line that duplicates the document title."""

    if not title:
        return content
    lines = content.splitlines()
    index = 0
    while index < len(lines) and not lines[index].strip():
        index += 1
    if index >= len(lines) or not lines[index].lstrip().startswith("# "):
        return content
    heading = lines[index].lstrip()[2:]
    normalized_heading = _WHITESPACE.sub(" ", heading).strip().casefold()
    normalized_title = _WHITESPACE.sub(" ", title).strip().casefold()
    if normalized_heading != normalized_title:
        return content
    return "\n".join(lines[index + 1 :]).lstrip("\n")


class DemoProvider(SearchProvider):
    """Deterministic offline provider backed by a small built-in corpus."""

    name = "demo"

    def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        if not query or not query.strip():
            raise ValueError("query must not be empty")
        limit = max(1, int(max_results))
        tokens = [
            token
            for token in re.findall(r"[a-z0-9]+", query.lower())
            if token not in _DEMO_STOPWORDS
        ]

        scored: list[tuple[int, int, _DemoPage, ExtractedPage]] = []
        for index, (page, extracted) in enumerate(_DEMO_INDEX):
            title = extracted.title.lower()
            snippet = page.snippet.lower()
            body = extracted.text.lower()
            score = 0
            for token in tokens:
                score += 3 * title.count(token)
                score += 2 * snippet.count(token)
                score += body.count(token)
            scored.append((score, index, page, extracted))

        # Stable sort: ties keep the corpus order, so output is reproducible.
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [
            SearchResult(
                title=extracted.title,
                url=page.url,
                snippet=page.snippet,
                domain=page.domain,
                published_at=page.published_at,
                language=page.language,
            )
            for _, _, page, extracted in scored[:limit]
        ]

    def fetch(self, url: str, max_characters: int = 6000) -> FetchedDocument:
        page = _DEMO_BY_URL.get(url)
        if page is None:
            raise ProviderError(
                f"Demo provider has no page for {url!r}; use --provider epochal for live pages."
            )
        extracted = page.extracted()
        content = extracted.text
        limit = max(1, int(max_characters))
        truncated = len(content) > limit
        if truncated:
            content = content[:limit].rstrip()
        return FetchedDocument(
            url=page.url,
            title=extracted.title,
            content=content,
            snippet=page.snippet,
            domain=page.domain,
            published_at=page.published_at,
            author="Demo Corpus",
            language=page.language,
            source=self.name,
            content_source="page",
            truncated=truncated,
        )


class EpochalProvider(SearchProvider):
    """Provider for Epochal's Live Search and Fetch endpoints.

    Reads ``EPOCHAL_API_KEY`` and an optional ``EPOCHAL_BASE_URL`` from the
    environment. The base URL defaults to ``https://api.epochal.com`` and may
    be supplied with or without a trailing ``/v1``.
    """

    name = "epochal"

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = 30.0,
    ) -> None:
        key = api_key if api_key is not None else os.environ.get("EPOCHAL_API_KEY", "")
        self._api_key = key.strip()
        raw_base = (
            base_url
            if base_url is not None
            else os.environ.get("EPOCHAL_BASE_URL", DEFAULT_EPOCHAL_BASE_URL)
        )
        self.base_url = (raw_base.strip() or DEFAULT_EPOCHAL_BASE_URL).rstrip("/")
        self.timeout = timeout

    def _endpoint(self, resource: str) -> str:
        resource = resource.lstrip("/")
        if self.base_url.endswith("/v1"):
            return f"{self.base_url}/{resource}"
        return f"{self.base_url}/v1/{resource}"

    def _require_api_key(self) -> str:
        if not self._api_key:
            raise ProviderConfigurationError(
                "EPOCHAL_API_KEY is not set. Export your Epochal API key, "
                "or run with --provider demo for the offline sample corpus."
            )
        return self._api_key

    @staticmethod
    def _format_api_error(body: str) -> str:
        cleaned = (body or "").strip()
        if not cleaned:
            return "empty response body"
        try:
            payload = json.loads(cleaned)
        except json.JSONDecodeError:
            return cleaned[:300]

        parts: list[str] = []

        def collect(obj: Any) -> None:
            if isinstance(obj, dict):
                error = obj.get("error")
                if isinstance(error, dict):
                    collect(error)
                elif isinstance(error, str) and error not in parts:
                    parts.append(error)
                for key in ("type", "message"):
                    value = obj.get(key)
                    if isinstance(value, str) and value and value not in parts:
                        parts.append(value)
            elif isinstance(obj, str) and obj and obj not in parts:
                parts.append(obj)

        collect(payload)
        return " — ".join(parts)[:400] if parts else cleaned[:300]

    def _post_json(self, resource: str, payload: dict[str, Any]) -> dict[str, Any]:
        api_key = self._require_api_key()
        request = urllib.request.Request(
            self._endpoint(resource),
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={
                "x-api-key": api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": USER_AGENT,
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            try:
                error_body = exc.read().decode("utf-8", "replace")
            except Exception:  # pragma: no cover - defensive against broken streams
                error_body = ""
            detail = self._format_api_error(error_body)
            hint = {
                401: " Check EPOCHAL_API_KEY.",
                402: " The Epochal quota may be exhausted or trial-only.",
                429: " Wait for Retry-After before retrying.",
            }.get(exc.code, "")
            detail_sentence = detail.rstrip(". ") or "request failed"
            raise ProviderHTTPError(
                f"Epochal API HTTP {exc.code}: {detail_sentence}.{hint}",
                status=exc.code,
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            raise ProviderError(f"Could not reach the Epochal API: {reason}") from exc

        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProviderResponseError("Epochal API returned invalid JSON.") from exc
        if not isinstance(parsed, dict):
            raise ProviderResponseError("Epochal API returned a non-object JSON response.")
        return parsed

    def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        if not query or not query.strip():
            raise ValueError("query must not be empty")
        num_results = max(1, min(int(max_results), MAX_EPOCHAL_RESULTS))
        payload = self._post_json(
            "search", {"query": query.strip(), "num_results": num_results}
        )
        raw_results = payload.get("results")
        if not isinstance(raw_results, list):
            raise ProviderResponseError("Epochal search response has no 'results' list.")

        results: list[SearchResult] = []
        for item in raw_results:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "").strip()
            if not url:
                continue

            def optional_string(key: str) -> str | None:
                value = item.get(key)
                return value if isinstance(value, str) and value else None

            results.append(
                SearchResult(
                    title=str(item.get("title") or "Untitled"),
                    url=url,
                    snippet=str(item.get("snippet") or ""),
                    domain=str(item.get("domain") or ""),
                    published_at=optional_string("published_at"),
                    language=optional_string("language"),
                    text=optional_string("text"),
                )
            )
        return results[:num_results]

    def fetch(self, url: str, max_characters: int = 6000) -> FetchedDocument:
        cleaned_url = (url or "").strip()
        parsed = urlparse(cleaned_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ProviderError(f"Epochal Fetch needs a full http(s) URL, got {url!r}.")
        max_chars = max(1, min(int(max_characters), MAX_EPOCHAL_CHARACTERS))
        payload = self._post_json(
            "fetch", {"url": cleaned_url, "max_characters": max_chars}
        )

        if payload.get("status") == "error":
            page_error = payload.get("page_error")
            message = "page could not be read"
            status_code: Any = None
            if isinstance(page_error, dict):
                message = str(page_error.get("message") or message)
                status_code = page_error.get("http_status_code")
            suffix = f" (HTTP {status_code})" if status_code is not None else ""
            raise ProviderResponseError(
                f"Epochal could not read {cleaned_url}: {message}{suffix}"
            )

        title = str(payload.get("title") or "")
        content = _strip_duplicate_markdown_heading(
            str(payload.get("content") or ""), title
        )
        if not content.strip():
            raise ProviderResponseError(
                f"Epochal returned no readable content for {cleaned_url}."
            )

        def optional_string(key: str) -> str | None:
            value = payload.get(key)
            return value if isinstance(value, str) and value else None

        return FetchedDocument(
            url=str(payload.get("final_url") or cleaned_url),
            title=title,
            content=content,
            snippet=str(payload.get("description") or ""),
            domain="",
            published_at=optional_string("published_at"),
            author=optional_string("author"),
            language=optional_string("language"),
            source=self.name,
            content_source="page",
            truncated=bool(payload.get("truncated")),
        )


def create_provider(name: str) -> SearchProvider:
    """Create a provider by its CLI name."""

    normalized = (name or "").strip().lower()
    if normalized == "demo":
        return DemoProvider()
    if normalized == "epochal":
        return EpochalProvider()
    raise ValueError(f"Unknown provider {name!r}; choose 'demo' or 'epochal'.")
