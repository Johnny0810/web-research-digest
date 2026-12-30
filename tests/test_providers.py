"""Tests for providers, including Epochal configuration and HTTP handling."""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import urllib.error

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from web_research_digest.models import FetchedDocument  # noqa: E402
from web_research_digest.providers import (  # noqa: E402
    DemoProvider,
    EpochalProvider,
    ProviderConfigurationError,
    ProviderError,
    ProviderHTTPError,
    ProviderResponseError,
    create_provider,
)


class DemoProviderTests(unittest.TestCase):
    def test_search_is_deterministic_and_ranks_relevant_pages_first(self) -> None:
        provider = DemoProvider()
        first = provider.search("python standard library html extraction", max_results=3)
        second = provider.search("python standard library html extraction", max_results=3)

        self.assertEqual(first, second)
        self.assertEqual(len(first), 3)
        self.assertIn("python-stdlib-web-extraction", first[0].url)
        self.assertEqual(len(provider.search("research", max_results=2)), 2)

    def test_fetch_returns_clean_text_without_navigation(self) -> None:
        provider = DemoProvider()
        doc = provider.fetch("https://example.org/notes/local-first-research")
        self.assertIsInstance(doc, FetchedDocument)
        self.assertEqual(doc.title, "Local-First Research Workflows for Small Teams")
        self.assertIn("Local-first research puts the working set", doc.content)
        self.assertNotIn("Demo corpus footer", doc.content)
        self.assertEqual(doc.source, "demo")
        self.assertEqual(doc.content_source, "page")
        self.assertGreater(doc.word_count, 50)

    def test_fetch_truncates_and_rejects_unknown_url(self) -> None:
        provider = DemoProvider()
        doc = provider.fetch(
            "https://example.org/notes/local-first-research", max_characters=40
        )
        self.assertTrue(doc.truncated)
        self.assertLessEqual(len(doc.content), 40)
        with self.assertRaises(ProviderError):
            provider.fetch("https://example.org/does-not-exist")

    def test_empty_query_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            DemoProvider().search("   ")

    def test_create_provider(self) -> None:
        self.assertIsInstance(create_provider("demo"), DemoProvider)
        self.assertIsInstance(create_provider("epochal"), EpochalProvider)
        with self.assertRaises(ValueError):
            create_provider("unknown")


class EpochalProviderTests(unittest.TestCase):
    def test_missing_api_key_raises_graceful_configuration_error(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            provider = EpochalProvider()
            with self.assertRaises(ProviderConfigurationError) as search_ctx:
                provider.search("test query")
            self.assertIn("EPOCHAL_API_KEY", str(search_ctx.exception))
            with self.assertRaises(ProviderConfigurationError) as fetch_ctx:
                provider.fetch("https://example.org")
            self.assertIn("EPOCHAL_API_KEY", str(fetch_ctx.exception))

    def test_endpoint_normalizes_trailing_slash_and_v1(self) -> None:
        plain = EpochalProvider(api_key="ek_test", base_url="https://api.example.test/")
        with_v1 = EpochalProvider(api_key="ek_test", base_url="https://api.example.test/v1/")
        self.assertEqual(plain._endpoint("search"), "https://api.example.test/v1/search")
        self.assertEqual(with_v1._endpoint("/fetch"), "https://api.example.test/v1/fetch")

    def test_reads_environment_variables(self) -> None:
        with patch.dict(
            os.environ,
            {"EPOCHAL_API_KEY": "ek_env", "EPOCHAL_BASE_URL": "https://env.example.test/v1"},
            clear=True,
        ):
            provider = EpochalProvider()
        self.assertEqual(provider._endpoint("search"), "https://env.example.test/v1/search")

    def test_search_maps_api_response_and_clamps_results(self) -> None:
        calls = []

        provider = EpochalProvider(api_key="ek_test")
        payload = {
            "request_id": "req_123",
            "results": [
                {
                    "title": "First result",
                    "url": "https://www.example.org/a",
                    "snippet": "Useful snippet",
                    "domain": "example.org",
                    "published_at": "2026-01-02T03:04:05Z",
                    "language": "en",
                    "entity": None,
                },
                {"title": "Missing URL", "snippet": "ignored"},
            ],
        }

        def fake_post(resource, body):
            calls.append((resource, body))
            return payload

        provider._post_json = fake_post  # type: ignore[method-assign]
        results = provider.search("  test query  ", max_results=50)

        self.assertEqual(calls, [("search", {"query": "test query", "num_results": 20})])
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].title, "First result")
        self.assertEqual(results[0].domain, "example.org")
        self.assertEqual(results[0].published_at, "2026-01-02T03:04:05Z")
        self.assertEqual(results[0].language, "en")
        self.assertEqual(results[0].text, None)
        self.assertEqual(results[0].url, "https://www.example.org/a")

    def test_search_rejects_response_without_results_list(self) -> None:
        provider = EpochalProvider(api_key="ek_test")
        provider._post_json = lambda resource, body: {"request_id": "req"}  # type: ignore[method-assign]
        with self.assertRaises(ProviderResponseError):
            provider.search("query")

    def test_fetch_maps_success_response(self) -> None:
        calls = []
        provider = EpochalProvider(api_key="ek_test")
        payload = {
            "request_id": "req_456",
            "status": "success",
            "source": "live",
            "url": "https://example.org/article",
            "final_url": "https://www.example.org/article/",
            "title": "Fetched title",
            "description": "Fetched description",
            "author": "Jane Doe",
            "published_at": "2026-02-03T04:05:06Z",
            "language": "en",
            "content": "# Fetched title\n\nClean markdown body.",
            "truncated": True,
        }

        def fake_post(resource, body):
            calls.append((resource, body))
            return payload

        provider._post_json = fake_post  # type: ignore[method-assign]
        doc = provider.fetch(" https://example.org/article ", max_characters=1234)

        self.assertEqual(calls, [("fetch", {"url": "https://example.org/article", "max_characters": 1234})])
        self.assertEqual(doc.url, "https://www.example.org/article/")
        self.assertEqual(doc.domain, "example.org")
        self.assertEqual(doc.title, "Fetched title")
        self.assertEqual(doc.snippet, "Fetched description")
        self.assertEqual(doc.author, "Jane Doe")
        self.assertEqual(doc.content, "Clean markdown body.")
        self.assertTrue(doc.truncated)
        self.assertEqual(doc.source, "epochal")

    def test_fetch_keeps_non_duplicate_markdown_heading(self) -> None:
        provider = EpochalProvider(api_key="ek_test")
        provider._post_json = lambda resource, body: {  # type: ignore[method-assign]
            "status": "success",
            "url": "https://example.org/why",
            "title": "Fetched title",
            "content": "# Why this matters\n\nBody text.",
        }
        doc = provider.fetch("https://example.org/why")
        self.assertEqual(doc.content, "# Why this matters\n\nBody text.")

    def test_fetch_page_error_becomes_response_error(self) -> None:
        provider = EpochalProvider(api_key="ek_test")
        provider._post_json = lambda resource, body: {  # type: ignore[method-assign]
            "status": "error",
            "page_error": {"http_status_code": 404, "message": "Page not found."},
            "content": "",
        }
        with self.assertRaises(ProviderResponseError) as ctx:
            provider.fetch("https://example.org/missing")
        self.assertIn("404", str(ctx.exception))
        self.assertIn("Page not found", str(ctx.exception))

    def test_fetch_rejects_invalid_url_before_request(self) -> None:
        provider = EpochalProvider(api_key="ek_test")
        with self.assertRaises(ProviderError):
            provider.fetch("not a url")

    def test_http_error_includes_status_and_api_detail(self) -> None:
        provider = EpochalProvider(api_key="ek_test")
        body = json.dumps(
            {"type": "invalid_api_key", "message": "The API key is invalid."}
        ).encode("utf-8")
        http_error = urllib.error.HTTPError(
            url="https://api.epochal.com/v1/search",
            code=401,
            msg="Unauthorized",
            hdrs={},
            fp=io.BytesIO(body),
        )
        with patch("urllib.request.urlopen", side_effect=http_error):
            with self.assertRaises(ProviderHTTPError) as ctx:
                provider.search("query")
        self.assertEqual(ctx.exception.status, 401)
        message = str(ctx.exception)
        self.assertIn("HTTP 401", message)
        self.assertIn("invalid_api_key", message)
        self.assertIn("EPOCHAL_API_KEY", message)


if __name__ == "__main__":
    unittest.main()
