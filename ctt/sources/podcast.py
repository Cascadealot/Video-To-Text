"""Podcast content source plugin.

Uses feedparser for RSS feed parsing and Whisper for audio transcription.
Handles RSS feed URLs and individual episode audio URLs.
"""

import re
import tempfile
import urllib.request
from pathlib import Path

import click

from ctt.sources.base import ContentMetadata, ContentSource
from ctt.transcriber import transcribe_audio, format_transcript

_PODCAST_FEED_PATTERNS = [
    r"(?:https?://).*(?:feed|rss|xml|atom)",
    r"(?:https?://).*\.(?:rss|xml|atom)$",
    r"(?:https?://)?feeds\.",
    r"(?:https?://)?anchor\.fm/",
]

_AUDIO_EXTENSIONS = (".mp3", ".m4a", ".ogg", ".wav", ".flac", ".aac")

_USER_AGENT = "CTT/0.1.0 (Content-To-Text knowledge tool)"


def _is_audio_url(url: str) -> bool:
    """Check if URL points to an audio file."""
    path = url.split("?")[0].lower()
    return any(path.endswith(ext) for ext in _AUDIO_EXTENSIONS)


def _is_feed_url(url: str) -> bool:
    """Check if URL looks like an RSS/Atom feed."""
    return any(re.match(pat, url, re.IGNORECASE) for pat in _PODCAST_FEED_PATTERNS)


def _parse_feed(url: str):
    """Parse an RSS/Atom feed. Returns feedparser result."""
    import feedparser
    return feedparser.parse(url)


def _find_audio_url(entry) -> str | None:
    """Extract the audio enclosure URL from a feed entry."""
    # Check enclosures first
    for enc in getattr(entry, "enclosures", []):
        if enc.get("type", "").startswith("audio/") or _is_audio_url(enc.get("href", "")):
            return enc["href"]

    # Check links
    for link in getattr(entry, "links", []):
        if link.get("type", "").startswith("audio/") or _is_audio_url(link.get("href", "")):
            return link["href"]

    return None


def _download_audio(url: str, output_path: str) -> bool:
    """Download an audio file from a URL."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
        with urllib.request.urlopen(req, timeout=300) as resp:
            Path(output_path).write_bytes(resp.read())
        return True
    except Exception:
        return False


class PodcastSource(ContentSource):
    """Podcast episode source using feedparser and Whisper."""

    name = "podcast"

    def __init__(self, model="small"):
        self.model = model

    def detect(self, url: str) -> bool:
        """Detect RSS feeds and direct audio URLs."""
        return _is_feed_url(url) or _is_audio_url(url)

    def get_metadata(self, url: str) -> ContentMetadata:
        if _is_audio_url(url):
            filename = url.split("/")[-1].split("?")[0]
            return ContentMetadata(
                source="podcast",
                source_id=_url_to_id(url),
                source_url=url,
                title=filename,
                author="Unknown",
                content_type="episode",
            )

        # Parse feed, return metadata for latest episode
        feed = _parse_feed(url)
        if feed.entries:
            entry = feed.entries[0]
            return _entry_to_metadata(entry, feed.feed, url)

        return ContentMetadata(
            source="podcast",
            source_id=_url_to_id(url),
            source_url=url,
            title=getattr(feed.feed, "title", "Unknown Podcast"),
            author=getattr(feed.feed, "author", "Unknown"),
            content_type="episode",
        )

    def fetch_content(self, url: str, work_dir: str) -> str | None:
        """Download audio and transcribe with Whisper."""
        audio_url = url

        if not _is_audio_url(url):
            # Parse feed and get first episode's audio
            feed = _parse_feed(url)
            if not feed.entries:
                return None
            audio_url = _find_audio_url(feed.entries[0])
            if not audio_url:
                return None

        # Download audio
        ext = Path(audio_url.split("?")[0]).suffix or ".mp3"
        audio_path = str(Path(work_dir) / f"episode{ext}")
        click.echo(f"  Downloading podcast audio...")
        if not _download_audio(audio_url, audio_path):
            click.echo("  Failed to download podcast audio.")
            return None

        # Transcribe
        result = transcribe_audio(audio_path, self.model)
        if result is None:
            return None
        return format_transcript(result.get("segments", []))

    def list_collection(self, url: str) -> list[ContentMetadata] | None:
        """List episodes in an RSS feed."""
        if _is_audio_url(url):
            return None

        feed = _parse_feed(url)
        if not feed.entries:
            return None

        return [
            _entry_to_metadata(entry, feed.feed, url)
            for entry in feed.entries
        ]

    def search(self, query: str, max_results: int = 10) -> list[ContentMetadata]:
        """Search podcasts via iTunes Search API."""
        import json
        import urllib.parse

        search_url = (
            f"https://itunes.apple.com/search?"
            f"term={urllib.parse.quote(query)}&media=podcast&limit={max_results}"
        )
        try:
            req = urllib.request.Request(search_url, headers={"User-Agent": _USER_AGENT})
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode())
        except Exception:
            return []

        return [
            ContentMetadata(
                source="podcast",
                source_id=str(r.get("collectionId", "")),
                source_url=r.get("feedUrl", ""),
                title=r.get("collectionName", "Unknown"),
                author=r.get("artistName", "Unknown"),
                content_type="episode",
                thumbnail=r.get("artworkUrl100"),
            )
            for r in data.get("results", [])
            if r.get("feedUrl")
        ]


def _entry_to_metadata(entry, feed_info, feed_url) -> ContentMetadata:
    """Convert a feedparser entry to ContentMetadata."""
    audio_url = _find_audio_url(entry)
    duration = getattr(entry, "itunes_duration", None)
    return ContentMetadata(
        source="podcast",
        source_id=getattr(entry, "id", _url_to_id(audio_url or feed_url)),
        source_url=audio_url or getattr(entry, "link", feed_url),
        title=getattr(entry, "title", "Unknown Episode"),
        author=getattr(feed_info, "title", getattr(feed_info, "author", "Unknown")),
        content_type="episode",
        duration=duration,
        thumbnail=getattr(feed_info, "image", {}).get("href") if hasattr(feed_info, "image") else None,
        metadata={"feed_url": feed_url},
    )


def _url_to_id(url: str) -> str:
    from hashlib import sha256
    return sha256(url.encode()).hexdigest()[:16]
