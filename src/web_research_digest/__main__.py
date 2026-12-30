"""Allow running the package with ``python -m web_research_digest``."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
