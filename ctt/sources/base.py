"""Base interface for content source plugins."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class ContentMetadata:
    """Metadata returned by a source before full content fetch."""
    source: str              # 'youtube', 'reddit', 'podcast', 'article'
    source_id: str           # Source-specific unique ID
    source_url: str          # Original URL
    title: str
    author: str
    content_type: str        # 'transcript', 'thread', 'article', 'episode'
    duration: str | None = None
    thumbnail: str | None = None
    metadata: dict | None = field(default_factory=dict)


class ContentSource(ABC):
    """Abstract base class for content source plugins.

    Each source knows how to detect, fetch metadata, and retrieve content
    from a specific type of URL (YouTube, Reddit, web articles, etc.).
    """
    name: str  # Source identifier, e.g. 'youtube'

    @abstractmethod
    def detect(self, url: str) -> bool:
        """Return True if this source handles the given URL."""

    @abstractmethod
    def get_metadata(self, url: str) -> ContentMetadata:
        """Fetch metadata without downloading full content."""

    @abstractmethod
    def fetch_content(self, url: str, work_dir: str) -> str | None:
        """Download/fetch content. Return path to content file or text."""

    def list_collection(self, url: str) -> list[ContentMetadata] | None:
        """For playlists, feeds, threads. Return None if not a collection."""
        return None

    def search(self, query: str, max_results: int = 10) -> list[ContentMetadata]:
        """Search this source. Default: not supported."""
        return []
