"""web-research-digest: compact web research digests with zero runtime dependencies."""

from .models import FetchedDocument, ResearchDigest, SearchResult

__all__ = ["FetchedDocument", "ResearchDigest", "SearchResult", "__version__"]
__version__ = "0.1.0"
