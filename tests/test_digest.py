"""Tests for digest construction and Markdown/JSON rendering."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from web_research_digest.digest import (  # noqa: E402
    build_digest,
    render_json,
    render_markdown,
    render_search_json,
    render_search_markdown,
)
from web_research_digest.models import FetchedDocument, SearchResult  # noqa: E402
from web_research_digest.providers import DemoProvider, ProviderError, SearchProvider  # noqa: E402

FIXED_TIME = "2026-12-31T00:00:00Z"


class _ListOnlyProvider(SearchProvider):
    name = "list-only"

    def __init__(self, results: list[SearchResult]) -> None:
        self._results = results

    def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        return self._results[:max_results]

    def fetch(self, url: str, max_characters: int = 6000) -> FetchedDocument:
        raise AssertionError("fetch should not be called for an empty result list")


class _FailingFetchProvider(SearchProvider):
    name = "flaky"

    def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        return [
            SearchResult(
                title="Page that fails",
                url="https://failing.example/article",
                snippet="A snippet fallback with enough words.",
                domain="failing.example",
            )
        ]

    def fetch(self, url: str, max_characters: int = 6000) -> FetchedDocument:
        raise ProviderError("upstream timeout")


class DigestTests(unittest.TestCase):
    def test_build_digest_from_demo_provider(self) -> None:
        digest = build_digest(
            DemoProvider(),
            "python standard library html extraction",
            max_results=2,
            generated_at=FIXED_TIME,
        )
        self.assertEqual(digest.query, "python standard library html extraction")
        self.assertEqual(digest.provider, "demo")
        self.assertEqual(digest.generated_at, FIXED_TIME)
        self.assertEqual(digest.source_count, 2)
        self.assertGreater(digest.total_words, 100)
        self.assertEqual(digest.warnings, ())
        self.assertEqual(digest.total_words, sum(d.word_count for d in digest.documents))
        self.assertTrue(digest.documents[0].content_source == "page")
        self.assertIn("python-stdlib-web-extraction", digest.documents[0].url)

    def test_markdown_digest_contains_citations_counts_and_text(self) -> None:
        digest = build_digest(
            DemoProvider(),
            "python standard library html extraction",
            max_results=2,
            generated_at=FIXED_TIME,
        )
        markdown = render_markdown(digest)

        self.assertTrue(markdown.startswith("# Research Digest: python standard library"))
        self.assertIn("- **Provider:** `demo`", markdown)
        self.assertIn(f"- **Generated (UTC):** {FIXED_TIME}", markdown)
        self.assertIn("- **Sources:** 2", markdown)
        self.assertIn(f"- **Total words:** {digest.total_words}", markdown)
        self.assertIn("## Overview", markdown)
        self.assertIn("1. [Extracting Readable Text with Python's Standard Library](", markdown)
        self.assertIn("## 1. Extracting Readable Text", markdown)
        self.assertIn("- **URL:** <https://example.org/guides/python-stdlib-web-extraction>", markdown)
        self.assertIn(f"- **Words:** {digest.documents[0].word_count} — page text", markdown)
        self.assertIn("html.parser", markdown)
        self.assertTrue(markdown.endswith("\n"))

    def test_json_digest_is_valid_and_structured(self) -> None:
        digest = build_digest(
            DemoProvider(),
            "ai agent context budget",
            max_results=1,
            max_characters=500,
            generated_at=FIXED_TIME,
        )
        rendered = render_json(digest)
        data = json.loads(rendered)

        self.assertEqual(data["query"], "ai agent context budget")
        self.assertEqual(data["provider"], "demo")
        self.assertEqual(data["generated_at"], FIXED_TIME)
        self.assertEqual(data["source_count"], 1)
        self.assertEqual(data["total_words"], digest.total_words)
        self.assertEqual(data["warnings"], [])
        self.assertEqual(len(data["documents"]), 1)

        document = data["documents"][0]
        self.assertEqual(document["rank"], 1)
        self.assertEqual(document["url"], "https://example.org/notes/ai-agent-context-budget")
        self.assertEqual(document["content_source"], "page")
        self.assertEqual(document["word_count"], len(document["content"].split()))
        self.assertTrue(document["truncated"])
        self.assertLessEqual(len(document["content"]), 500)
        self.assertTrue(rendered.endswith("\n"))

    def test_fetch_failure_falls_back_to_labeled_snippet(self) -> None:
        digest = build_digest(
            _FailingFetchProvider(), "failing article", max_results=1, generated_at=FIXED_TIME
        )
        self.assertEqual(digest.source_count, 1)
        document = digest.documents[0]
        self.assertEqual(document.content_source, "snippet")
        self.assertEqual(document.content, "A snippet fallback with enough words.")
        self.assertEqual(len(digest.warnings), 1)
        self.assertIn("upstream timeout", digest.warnings[0])

        markdown = render_markdown(digest)
        self.assertIn("snippet fallback", markdown)
        self.assertIn("## Warnings", markdown)
        self.assertIn("search snippet (page fetch unavailable)", markdown)

        data = json.loads(render_json(digest))
        self.assertEqual(data["documents"][0]["content_source"], "snippet")
        self.assertEqual(len(data["warnings"]), 1)

    def test_empty_result_set_renders_cleanly(self) -> None:
        digest = build_digest(
            _ListOnlyProvider([]), "nothing here", generated_at=FIXED_TIME
        )
        self.assertEqual(digest.source_count, 0)
        self.assertEqual(digest.total_words, 0)
        markdown = render_markdown(digest)
        self.assertIn("No sources were returned for this query.", markdown)
        data = json.loads(render_json(digest))
        self.assertEqual(data["documents"], [])

    def test_markdown_escapes_link_brackets_in_titles(self) -> None:
        class BracketProvider(SearchProvider):
            name = "brackets"

            def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
                return [
                    SearchResult(
                        title="Notes [draft]",
                        url="https://example.org/draft",
                        snippet="Body copy.",
                    )
                ]

            def fetch(self, url: str, max_characters: int = 6000) -> FetchedDocument:
                return FetchedDocument(
                    url=url, title="Notes [draft]", content="Body copy.", source=self.name
                )

        markdown = render_markdown(
            build_digest(BracketProvider(), "draft", generated_at=FIXED_TIME)
        )
        self.assertIn(r"1. [Notes \[draft\]](https://example.org/draft)", markdown)

    def test_search_renderers(self) -> None:
        results = DemoProvider().search("research", max_results=2)

        markdown = render_search_markdown("research", "demo", results)
        self.assertIn("# Search Results: research", markdown)
        self.assertIn("- **Results:** 2", markdown)
        self.assertIn("## 1.", markdown)
        self.assertIn("- **URL:** <https://", markdown)

        data = json.loads(render_search_json("research", "demo", results))
        self.assertEqual(data["query"], "research")
        self.assertEqual(data["provider"], "demo")
        self.assertEqual(data["result_count"], 2)
        self.assertEqual(data["results"][0]["rank"], 1)
        self.assertEqual(data["results"][0]["url"], results[0].url)
        self.assertNotIn("text", data["results"][0])

    def test_empty_query_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_digest(DemoProvider(), "  ")


if __name__ == "__main__":
    unittest.main()
