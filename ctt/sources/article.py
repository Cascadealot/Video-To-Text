"""Web article content source plugin.

Uses trafilatura for article content extraction (strips nav, ads, keeps body).
Acts as the fallback source for any HTTP URL not matched by other sources.
"""

import re

from ctt.sources.base import ContentMetadata, ContentSource


class ArticleSource(ContentSource):
    """Web article source using trafilatura for content extraction."""

    name = "article"

    def detect(self, url: str) -> bool:
        """Match any HTTP(S) URL -- this is the fallback source."""
        return bool(re.match(r"https?://", url))

    def get_metadata(self, url: str) -> ContentMetadata:
        import trafilatura

        downloaded = trafilatura.fetch_url(url)
        meta = trafilatura.extract_metadata(downloaded, default_url=url) if downloaded else None

        if meta:
            title = meta.title or "Untitled"
            author = meta.author or meta.sitename or _domain_from_url(url)
        else:
            title = "Untitled"
            author = _domain_from_url(url)

        return ContentMetadata(
            source="article",
            source_id=_url_to_id(url),
            source_url=url,
            title=title,
            author=author,
            content_type="article",
            metadata={"sitename": meta.sitename if meta else None},
        )

    def fetch_content(self, url: str, work_dir: str) -> str | None:
        """Extract article text using trafilatura."""
        import trafilatura

        downloaded = trafilatura.fetch_url(url)
        if not downloaded:
            return None

        text = trafilatura.extract(
            downloaded,
            include_comments=False,
            include_tables=True,
            favor_recall=True,
        )
        return text if text else None

    def list_collection(self, url: str) -> list[ContentMetadata] | None:
        """Articles don't have collections (RSS handled by podcast source)."""
        return None

    def search(self, query: str, max_results: int = 10) -> list[ContentMetadata]:
        """Web article search not supported."""
        return []


def _domain_from_url(url: str) -> str:
    """Extract domain from URL for author fallback."""
    match = re.search(r"https?://(?:www\.)?([^/]+)", url)
    return match.group(1) if match else "unknown"


def _url_to_id(url: str) -> str:
    """Generate a stable ID from a URL."""
    from hashlib import sha256
    return sha256(url.encode()).hexdigest()[:16]
