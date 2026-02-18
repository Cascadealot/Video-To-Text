"""YouTube content source plugin.

Wraps existing VTT functions (yt-dlp + Whisper) behind the ContentSource interface.
"""

import re
import tempfile
from pathlib import Path

from ctt.sources.base import ContentMetadata, ContentSource

# Reuse existing CTT implementations to avoid duplication
from ctt.playlist import get_playlist_urls, is_playlist_url
from ctt.scheduler import search_youtube
from ctt.transcriber import (
    download_audio,
    format_transcript,
    get_video_metadata,
    transcribe_audio,
)

_YOUTUBE_PATTERNS = [
    r"(?:https?://)?(?:www\.)?youtube\.com/",
    r"(?:https?://)?youtu\.be/",
    r"(?:https?://)?music\.youtube\.com/",
]


class YouTubeSource(ContentSource):
    """YouTube video/playlist source using yt-dlp and Whisper."""

    name = "youtube"

    def __init__(self, model="small", cookies_from_browser=None):
        self.model = model
        self.cookies_from_browser = cookies_from_browser

    def detect(self, url: str) -> bool:
        return any(re.match(pat, url) for pat in _YOUTUBE_PATTERNS)

    def get_metadata(self, url: str) -> ContentMetadata:
        meta = get_video_metadata(url)
        video_id = meta.get("id", "")
        return ContentMetadata(
            source="youtube",
            source_id=video_id,
            source_url=url,
            title=meta.get("title", "Untitled"),
            author=meta.get("channel", "Unknown"),
            content_type="transcript",
            duration=meta.get("duration_string"),
            thumbnail=f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg" if video_id else None,
        )

    def fetch_content(self, url: str, work_dir: str) -> str | None:
        """Download audio and transcribe with Whisper. Returns transcript text."""
        audio_path = str(Path(work_dir) / "audio.wav")
        if not download_audio(url, audio_path, self.cookies_from_browser):
            return None
        result = transcribe_audio(audio_path, self.model)
        if result is None:
            return None
        return format_transcript(result.get("segments", []))

    def list_collection(self, url: str) -> list[ContentMetadata] | None:
        if not is_playlist_url(url):
            return None
        entries = get_playlist_urls(url)
        if not entries:
            return None
        result = []
        for e in entries:
            vid_url = e["url"]
            if not vid_url.startswith("http"):
                vid_id = vid_url
                full_url = f"https://www.youtube.com/watch?v={vid_url}"
            else:
                vid_id = vid_url.split("v=")[-1].split("&")[0] if "v=" in vid_url else vid_url
                full_url = vid_url
            result.append(ContentMetadata(
                source="youtube",
                source_id=vid_id,
                source_url=full_url,
                title=e.get("title", "Unknown"),
                author="",
                content_type="transcript",
                thumbnail=f"https://i.ytimg.com/vi/{vid_id}/mqdefault.jpg",
            ))
        return result

    def search(self, query: str, max_results: int = 10) -> list[ContentMetadata]:
        entries = search_youtube(query, max_results)
        return [
            ContentMetadata(
                source="youtube",
                source_id=e["id"],
                source_url=f"https://www.youtube.com/watch?v={e['id']}",
                title=e.get("title", "Unknown"),
                author="",
                content_type="transcript",
                thumbnail=f"https://i.ytimg.com/vi/{e['id']}/mqdefault.jpg",
            )
            for e in entries
        ]
