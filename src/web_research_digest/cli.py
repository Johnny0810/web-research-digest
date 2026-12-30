"""Command-line interface for web-research-digest."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from . import __version__
from .digest import (
    build_digest,
    render_json,
    render_markdown,
    render_search_json,
    render_search_markdown,
)
from .providers import ProviderError, create_provider


def _bounded_int(label: str, minimum: int, maximum: int):
    def parse(value: str) -> int:
        try:
            number = int(value)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(f"{label} must be an integer") from exc
        if not minimum <= number <= maximum:
            raise argparse.ArgumentTypeError(
                f"{label} must be between {minimum} and {maximum}"
            )
        return number

    return parse


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="web-research-digest",
        description=(
            "Search web sources, extract clean page text, and export cited "
            "Markdown or JSON research digests. Runs offline with --provider demo."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    def add_common(subparser: argparse.ArgumentParser, *, digest: bool) -> None:
        subparser.add_argument("query", help="Research question or search query")
        subparser.add_argument(
            "--provider",
            choices=("demo", "epochal"),
            default="demo",
            help="Search provider (default: demo; 'epochal' reads EPOCHAL_API_KEY)",
        )
        subparser.add_argument(
            "--max-results",
            type=_bounded_int("--max-results", 1, 20),
            default=5,
            help="Maximum number of results (1-20, default: 5)",
        )
        subparser.add_argument(
            "--format",
            choices=("markdown", "json"),
            default="markdown",
            help="Output format (default: markdown)",
        )
        subparser.add_argument(
            "--out",
            metavar="PATH",
            help="Write output to PATH instead of stdout (use '-' for stdout)",
        )
        if digest:
            subparser.add_argument(
                "--max-characters",
                type=_bounded_int("--max-characters", 1, 1_000_000),
                default=6000,
                help="Maximum characters fetched per page (default: 6000)",
            )

    search_parser = subparsers.add_parser(
        "search",
        help="List ranked search results without fetching full page text",
    )
    add_common(search_parser, digest=False)

    digest_parser = subparsers.add_parser(
        "digest",
        help="Search, fetch pages, and build a cited Markdown or JSON digest",
    )
    add_common(digest_parser, digest=True)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        provider = create_provider(args.provider)
        if args.command == "search":
            results = provider.search(args.query, max_results=args.max_results)
            if args.format == "json":
                output = render_search_json(args.query.strip(), provider.name, results)
            else:
                output = render_search_markdown(args.query.strip(), provider.name, results)
        else:
            digest = build_digest(
                provider,
                args.query,
                max_results=args.max_results,
                max_characters=args.max_characters,
            )
            if args.format == "json":
                output = render_json(digest)
            else:
                output = render_markdown(digest)
    except (ProviderError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.out and args.out != "-":
        try:
            Path(args.out).write_text(output, encoding="utf-8")
        except OSError as exc:
            print(f"Error: could not write {args.out}: {exc}", file=sys.stderr)
            return 1
    else:
        try:
            sys.stdout.write(output)
        except BrokenPipeError:
            return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
