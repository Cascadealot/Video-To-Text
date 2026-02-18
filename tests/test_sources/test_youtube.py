"""Tests for the YouTube content source plugin."""

from unittest.mock import patch

import pytest

from ctt.sources.youtube import YouTubeSource
from ctt.sources.base import ContentMetadata


@pytest.fixture
def source():
    return YouTubeSource(model="tiny")


class TestDetect:
    def test_standard_url(self, source):
        assert source.detect("https://www.youtube.com/watch?v=abc123")

    def test_short_url(self, source):
        assert source.detect("https://youtu.be/abc123")

    def test_music_url(self, source):
        assert source.detect("https://music.youtube.com/watch?v=abc123")

    def test_playlist_url(self, source):
        assert source.detect("https://www.youtube.com/playlist?list=PLxyz")

    def test_non_youtube(self, source):
        assert not source.detect("https://www.reddit.com/r/python")

    def test_non_youtube_article(self, source):
        assert not source.detect("https://example.com/article")

    def test_no_scheme(self, source):
        assert source.detect("youtube.com/watch?v=abc123")


class TestGetMetadata:
    @patch("ctt.sources.youtube.get_video_metadata")
    def test_returns_content_metadata(self, mock_meta, source):
        mock_meta.return_value = {
            "title": "Test Video",
            "channel": "Test Channel",
            "duration_string": "5:30",
            "id": "abc123",
        }
        meta = source.get_metadata("https://www.youtube.com/watch?v=abc123")
        assert isinstance(meta, ContentMetadata)
        assert meta.source == "youtube"
        assert meta.source_id == "abc123"
        assert meta.title == "Test Video"
        assert meta.author == "Test Channel"
        assert meta.content_type == "transcript"
        assert meta.duration == "5:30"
        assert "abc123" in meta.thumbnail

    @patch("ctt.sources.youtube.get_video_metadata")
    def test_handles_missing_fields(self, mock_meta, source):
        mock_meta.return_value = {"title": "Untitled", "channel": "Unknown",
                                  "duration_string": "Unknown", "id": ""}
        meta = source.get_metadata("https://www.youtube.com/watch?v=bad")
        assert meta.title == "Untitled"
        assert meta.author == "Unknown"


class TestFetchContent:
    @patch("ctt.sources.youtube.format_transcript")
    @patch("ctt.sources.youtube.transcribe_audio")
    @patch("ctt.sources.youtube.download_audio")
    def test_success(self, mock_dl, mock_transcribe, mock_format, source, tmp_path):
        mock_dl.return_value = True
        mock_transcribe.return_value = {"segments": [{"text": "hello", "start": 0, "end": 1}]}
        mock_format.return_value = "hello"
        result = source.fetch_content("https://youtube.com/watch?v=abc", str(tmp_path))
        assert result == "hello"
        mock_dl.assert_called_once()
        mock_transcribe.assert_called_once()

    @patch("ctt.sources.youtube.download_audio")
    def test_download_fails(self, mock_dl, source, tmp_path):
        mock_dl.return_value = False
        result = source.fetch_content("https://youtube.com/watch?v=abc", str(tmp_path))
        assert result is None

    @patch("ctt.sources.youtube.transcribe_audio")
    @patch("ctt.sources.youtube.download_audio")
    def test_transcribe_fails(self, mock_dl, mock_transcribe, source, tmp_path):
        mock_dl.return_value = True
        mock_transcribe.return_value = None
        result = source.fetch_content("https://youtube.com/watch?v=abc", str(tmp_path))
        assert result is None


class TestListCollection:
    @patch("ctt.sources.youtube.get_playlist_urls")
    @patch("ctt.sources.youtube.is_playlist_url")
    def test_playlist(self, mock_is_pl, mock_get_pl, source):
        mock_is_pl.return_value = True
        mock_get_pl.return_value = [
            {"url": "vid1", "title": "Video 1"},
            {"url": "vid2", "title": "Video 2"},
        ]
        result = source.list_collection("https://youtube.com/playlist?list=PLxyz")
        assert len(result) == 2
        assert result[0].source_id == "vid1"
        assert result[0].title == "Video 1"
        assert all(isinstance(r, ContentMetadata) for r in result)

    @patch("ctt.sources.youtube.is_playlist_url")
    def test_not_playlist(self, mock_is_pl, source):
        mock_is_pl.return_value = False
        assert source.list_collection("https://youtube.com/watch?v=abc") is None


class TestSearch:
    @patch("ctt.sources.youtube.search_youtube")
    def test_search(self, mock_search, source):
        mock_search.return_value = [
            {"id": "vid1", "title": "Result 1"},
            {"id": "vid2", "title": "Result 2"},
        ]
        results = source.search("machine learning", max_results=5)
        assert len(results) == 2
        assert results[0].source_id == "vid1"
        assert results[0].source_url == "https://www.youtube.com/watch?v=vid1"
        mock_search.assert_called_once_with("machine learning", 5)

    @patch("ctt.sources.youtube.search_youtube")
    def test_empty_search(self, mock_search, source):
        mock_search.return_value = []
        assert source.search("gibberish query xyz") == []
