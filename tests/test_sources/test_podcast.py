"""Tests for the Podcast content source plugin."""

from unittest.mock import patch, MagicMock

import pytest

from ctt.sources.podcast import (
    PodcastSource, _is_audio_url, _is_feed_url, _find_audio_url,
)
from ctt.sources.base import ContentMetadata


@pytest.fixture
def source():
    return PodcastSource(model="tiny")


def _mock_feed():
    """Create a mock feedparser result."""
    feed = MagicMock()
    feed.feed.title = "Test Podcast"
    feed.feed.author = "Host Name"
    feed.feed.image = {"href": "https://example.com/cover.jpg"}

    entry1 = MagicMock()
    entry1.title = "Episode 1: Introduction"
    entry1.id = "ep1"
    entry1.link = "https://example.com/ep1"
    entry1.enclosures = [{"type": "audio/mpeg", "href": "https://cdn.example.com/ep1.mp3"}]
    entry1.links = []
    entry1.itunes_duration = "45:30"

    entry2 = MagicMock()
    entry2.title = "Episode 2: Deep Dive"
    entry2.id = "ep2"
    entry2.link = "https://example.com/ep2"
    entry2.enclosures = [{"type": "audio/mpeg", "href": "https://cdn.example.com/ep2.mp3"}]
    entry2.links = []
    entry2.itunes_duration = "1:02:15"

    feed.entries = [entry1, entry2]
    return feed


class TestDetect:
    def test_rss_feed(self, source):
        assert source.detect("https://example.com/feed.xml")
        assert source.detect("https://example.com/podcast.rss")
        assert source.detect("https://feeds.example.com/mypodcast")
        assert source.detect("https://anchor.fm/my-podcast")

    def test_audio_files(self, source):
        assert source.detect("https://cdn.example.com/episode.mp3")
        assert source.detect("https://cdn.example.com/episode.m4a")
        assert source.detect("https://cdn.example.com/audio.ogg")

    def test_non_podcast(self, source):
        assert not source.detect("https://www.youtube.com/watch?v=abc")
        assert not source.detect("https://example.com/article")
        assert not source.detect("https://reddit.com/r/python")


class TestGetMetadata:
    @patch("ctt.sources.podcast._parse_feed")
    def test_feed_url(self, mock_parse, source):
        mock_parse.return_value = _mock_feed()
        meta = source.get_metadata("https://example.com/feed.xml")
        assert isinstance(meta, ContentMetadata)
        assert meta.source == "podcast"
        assert meta.title == "Episode 1: Introduction"
        assert meta.content_type == "episode"
        assert meta.duration == "45:30"

    def test_audio_url(self, source):
        meta = source.get_metadata("https://cdn.example.com/episode-42.mp3")
        assert meta.source == "podcast"
        assert meta.title == "episode-42.mp3"
        assert meta.content_type == "episode"


class TestFetchContent:
    @patch("ctt.sources.podcast.format_transcript", return_value="transcribed text")
    @patch("ctt.sources.podcast.transcribe_audio", return_value={"segments": []})
    @patch("ctt.sources.podcast._download_audio", return_value=True)
    def test_audio_url(self, mock_dl, mock_transcribe, mock_format, source, tmp_path):
        content = source.fetch_content("https://cdn.example.com/ep.mp3", str(tmp_path))
        assert content == "transcribed text"
        mock_dl.assert_called_once()
        mock_transcribe.assert_called_once()

    @patch("ctt.sources.podcast._download_audio", return_value=False)
    def test_download_fails(self, mock_dl, source, tmp_path):
        content = source.fetch_content("https://cdn.example.com/ep.mp3", str(tmp_path))
        assert content is None

    @patch("ctt.sources.podcast.format_transcript", return_value="text")
    @patch("ctt.sources.podcast.transcribe_audio", return_value={"segments": []})
    @patch("ctt.sources.podcast._download_audio", return_value=True)
    @patch("ctt.sources.podcast._parse_feed")
    def test_feed_url_fetches_first_episode(self, mock_parse, mock_dl, mock_tr, mock_fmt, source, tmp_path):
        mock_parse.return_value = _mock_feed()
        content = source.fetch_content("https://example.com/feed.xml", str(tmp_path))
        assert content == "text"
        # Should have downloaded the first episode's audio URL
        mock_dl.assert_called_once()
        call_url = mock_dl.call_args[0][0]
        assert "ep1.mp3" in call_url


class TestListCollection:
    @patch("ctt.sources.podcast._parse_feed")
    def test_feed_lists_episodes(self, mock_parse, source):
        mock_parse.return_value = _mock_feed()
        result = source.list_collection("https://example.com/feed.xml")
        assert result is not None
        assert len(result) == 2
        assert result[0].title == "Episode 1: Introduction"
        assert result[1].title == "Episode 2: Deep Dive"
        assert all(isinstance(r, ContentMetadata) for r in result)

    def test_audio_url_not_collection(self, source):
        assert source.list_collection("https://cdn.example.com/ep.mp3") is None


class TestHelpers:
    def test_is_audio_url(self):
        assert _is_audio_url("https://example.com/file.mp3")
        assert _is_audio_url("https://example.com/file.m4a?token=abc")
        assert _is_audio_url("https://example.com/file.ogg")
        assert not _is_audio_url("https://example.com/page.html")
        assert not _is_audio_url("https://example.com/video.mp4")

    def test_is_feed_url(self):
        assert _is_feed_url("https://example.com/feed.xml")
        assert _is_feed_url("https://feeds.example.com/podcast")
        assert _is_feed_url("https://anchor.fm/show")
        assert not _is_feed_url("https://example.com/article")

    def test_find_audio_url_from_enclosure(self):
        entry = MagicMock()
        entry.enclosures = [{"type": "audio/mpeg", "href": "https://cdn.example.com/ep.mp3"}]
        entry.links = []
        assert _find_audio_url(entry) == "https://cdn.example.com/ep.mp3"

    def test_find_audio_url_from_link(self):
        entry = MagicMock()
        entry.enclosures = []
        entry.links = [{"type": "audio/mpeg", "href": "https://cdn.example.com/ep.mp3"}]
        assert _find_audio_url(entry) == "https://cdn.example.com/ep.mp3"

    def test_find_audio_url_none(self):
        entry = MagicMock()
        entry.enclosures = []
        entry.links = []
        assert _find_audio_url(entry) is None
