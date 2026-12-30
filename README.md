# web-research-digest

[![CI](https://github.com/Johnny0810/web-research-digest/actions/workflows/ci.yml/badge.svg)](https://github.com/Johnny0810/web-research-digest/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

A lightweight, **zero-dependency Python CLI** that searches web sources, extracts clean page text, and exports a cited research digest as Markdown or JSON. It is designed for AI agents, note-taking pipelines, and anyone who wants a small, inspectable research helper instead of a framework.

- **Standard library only** at runtime (Python 3.10+).
- **Two providers**: offline `demo` corpus and live `epochal` search + fetch.
- **Readable Markdown** for people; **structured JSON** for agents and scripts.
- **Resilient digests**: a page that cannot be fetched falls back to a clearly labeled search snippet.
- **Small, tested codebase** with an MIT license.

## Quickstart

Requires Python 3.10 or newer. No API key or network connection is needed for the demo provider.

```bash
git clone https://github.com/Johnny0810/web-research-digest.git
cd web-research-digest

python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e .

# Create a Markdown digest from the built-in offline corpus
web-research-digest digest "local-first research workflows" --provider demo
```

You can also run it without installing:

```bash
PYTHONPATH=src python3 -m web_research_digest digest "python standard library html extraction"
```

### More examples

```bash
# Ranked search listings only (no page fetches)
web-research-digest search "ai agent context budget" --provider demo --max-results 3

# Machine-readable JSON written to a file
web-research-digest digest "reproducible command-line tools" \
  --provider demo --max-results 2 --format json --out digest.json

# Trim long pages while building the digest
web-research-digest digest "research digest writing" \
  --provider demo --max-characters 1200
```

Example Markdown structure:

```markdown
# Research Digest: local-first research workflows

- **Provider:** `demo`
- **Sources:** 2
- **Total words:** 267

## Overview
1. [Local-First Research Workflows for Small Teams](https://example.org/notes/local-first-research) — 138 words
2. ...

## 1. Local-First Research Workflows for Small Teams
- **URL:** <https://example.org/notes/local-first-research>
- **Domain:** example.org
- **Published:** 2026-09-14T08:30:00Z
- **Words:** 138 — page text

...
```

## Using the Epochal API

The `epochal` provider calls the live [Epochal API](https://docs.epochal.com/): a `POST /v1/search` request ranks the web, and a `POST /v1/fetch` request reads each selected page and returns clean markdown. Set your key in the environment — never in source code:

```bash
export EPOCHAL_API_KEY="ek_..."

web-research-digest digest "european battery gigafactory delays 2026" \
  --provider epochal --max-results 3 --format markdown
```

| Environment variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `EPOCHAL_API_KEY` | Yes for `--provider epochal` | — | Sent in the `x-api-key` header. |
| `EPOCHAL_BASE_URL` | No | `https://api.epochal.com` | Override the API origin (a trailing `/v1` is accepted). |

Notes:

- The provider sends `x-api-key` and `Content-Type: application/json`, matching the Epochal API docs.
- Search requests use `num_results` (the API rejects unknown fields such as `limit`). CLI `--max-results` is bounded to 1–20.
- During `digest`, each result is read with `/v1/fetch`. If an individual page fails, the digest records a warning and uses the search snippet instead of aborting.
- Calls to Epochal consume credits according to your Epochal plan. Demo mode never makes network requests.
- Errors are reported with the HTTP status, Epochal's error `type`/`message` when available, and a short hint for 401, 402, and 429 responses.

## CLI reference

```
web-research-digest search QUERY [options]
web-research-digest digest QUERY [options]
web-research-digest --version
```

| Option | Commands | Default | Description |
| --- | --- | --- | --- |
| `--provider demo\|epochal` | both | `demo` | Search and fetch backend. |
| `--max-results 1..20` | both | `5` | Maximum results to return. |
| `--format markdown\|json` | both | `markdown` | Output format. |
| `--out PATH` | both | stdout | Write output to a file (`-` means stdout). |
| `--max-characters 1..1000000` | `digest` | `6000` | Maximum fetched characters per page. |

Exit codes: `0` success, `1` output-file write failure, `2` invalid arguments or provider/configuration error.

## Architecture overview

```
src/web_research_digest/
├── __init__.py       package version and public models
├── __main__.py       `python -m web_research_digest` entry point
├── cli.py            argparse CLI: search, digest, output routing
├── models.py         dataclasses: SearchResult, FetchedDocument, ResearchDigest
├── html_extract.py   stdlib html.parser HTML → clean paragraphs + title
├── providers.py      SearchProvider interface, DemoProvider, EpochalProvider
└── digest.py         digest construction, Markdown/JSON renderers
```

The data flow is intentionally simple:

```text
query ──► SearchProvider.search ──► [SearchResult, ...]
                                      │
                                      ▼
                          SearchProvider.fetch (per result)
                                      │
                                      ▼
                  [FetchedDocument, ...] ──► ResearchDigest
                                      │
                         ┌────────────┴────────────┐
                         ▼                         ▼
                 render_markdown           render_json
```

- **`html_extract.py`** drops scripts, styles, navigation, footers, forms, and hidden nodes, preserves paragraph boundaries, decodes entities, and falls back to the first `<h1>` when `<title>` is missing.
- **`DemoProvider`** ships a small deterministic six-page corpus so examples and tests are reproducible offline.
- **`EpochalProvider`** uses only `urllib.request` and converts HTTP/response failures into clear typed errors.
- **`ResearchDigest`** keeps the query, provider, UTC timestamp, per-source metadata, word counts, truncation flags, and fallback warnings.

## Output schema (JSON)

`web-research-digest digest ... --format json` emits:

```json
{
  "query": "local-first research workflows",
  "provider": "demo",
  "generated_at": "2026-12-31T00:00:00Z",
  "source_count": 2,
  "total_words": 267,
  "warnings": [],
  "documents": [
    {
      "rank": 1,
      "title": "Local-First Research Workflows for Small Teams",
      "url": "https://example.org/notes/local-first-research",
      "domain": "example.org",
      "published_at": "2026-09-14T08:30:00Z",
      "author": "Demo Corpus",
      "language": "en",
      "word_count": 138,
      "content_source": "page",
      "truncated": false,
      "snippet": "...",
      "content": "..."
    }
  ]
}
```

`content_source` is `"page"` for extracted page text and `"snippet"` when the page could not be fetched. `search --format json` returns `query`, `provider`, `result_count`, and ranked `results`.

## Testing

The suite uses only `unittest`, makes no network calls, and needs no API key:

```bash
python3 -m unittest discover -s tests -v
```

Coverage includes HTML extraction, demo ranking, Epochal request/response mapping, missing-key handling, HTTP error formatting, Markdown and JSON digest rendering, snippet fallback, and CLI end-to-end runs in demo mode. GitHub Actions runs the same command on Python 3.11 and 3.12 for pushes and pull requests.

## Roadmap

- Additional search providers behind the same `SearchProvider` interface.
- Optional digest caching and incremental refresh.
- Epochal Time Portal support for point-in-time research.
- Richer HTML extraction heuristics while keeping zero runtime dependencies.

## Contributing

Issues and focused pull requests are welcome. Please keep the runtime dependency-free, run `python3 -m unittest discover -s tests -v` before opening a PR, and include tests for behavior changes.

## License

MIT © 2026 Johnny0810. See [LICENSE](LICENSE).
