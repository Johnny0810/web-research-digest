"""Tests for the standard-library HTML extractor."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from web_research_digest.html_extract import extract_html, extract_text, extract_title  # noqa: E402


class HtmlExtractTests(unittest.TestCase):
    def test_extracts_title_and_paragraphs_while_stripping_chrome(self) -> None:
        html = """\
        <!doctype html>
        <html>
          <head>
            <title>  Example &amp; Page  </title>
            <style>.hidden { display: none; }</style>
            <script>throw new Error("must not appear");</script>
          </head>
          <body>
            <nav>
              <ul>
                <li><a href="/">Home</a>
                <li><a href="/about">About</a>
              </ul>
            </nav>
            <main>
              <h1>Example Page Heading</h1>
              <p>First paragraph with A &amp; B and&nbsp;spacing.</p>
              <p>Second paragraph with <strong>bold</strong> text.</p>
              <div hidden>secret hidden text</div>
              <div aria-hidden="true">also secret</div>
            </main>
            <footer>Copyright footer</footer>
          </body>
        </html>
        """
        page = extract_html(html)

        self.assertEqual(page.title, "Example & Page")
        self.assertIn("First paragraph with A & B and spacing.", page.text)
        self.assertIn("Second paragraph with bold text.", page.text)
        self.assertIn("First paragraph with A & B and spacing.\n\nSecond paragraph", page.text)
        for unwanted in ("Home", "About", "Copyright footer", "secret", "throw new Error", "display: none"):
            self.assertNotIn(unwanted, page.text)
        self.assertEqual(page.word_count, len(page.text.split()))

    def test_title_falls_back_to_first_visible_h1(self) -> None:
        html = """
        <html><body>
          <h1 hidden>Hidden heading</h1>
          <h1>Fallback <em>Title</em></h1>
          <p>Body copy.</p>
          <h1>Second heading</h1>
        </body></html>
        """
        page = extract_html(html)
        self.assertEqual(page.title, "Fallback Title")
        self.assertEqual(page.text, "Body copy.\n\nSecond heading")

    def test_handles_empty_and_text_only_input(self) -> None:
        self.assertEqual(extract_html("").title, "")
        self.assertEqual(extract_html("").text, "")
        self.assertEqual(extract_html("").word_count, 0)
        page = extract_html("Just plain text &amp; entities")
        self.assertEqual(page.title, "")
        self.assertEqual(page.text, "Just plain text & entities")
        self.assertEqual(page.word_count, 5)

    def test_convenience_helpers(self) -> None:
        html = "<html><head><title>Helpers</title></head><body><p>One two three.</p></body></html>"
        self.assertEqual(extract_title(html), "Helpers")
        self.assertEqual(extract_text(html), "One two three.")


if __name__ == "__main__":
    unittest.main()
