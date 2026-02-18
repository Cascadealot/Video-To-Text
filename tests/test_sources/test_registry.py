"""Tests for source registry and auto-detection."""

import pytest

from ctt.sources import detect_source, get_source_names, SOURCE_CLASSES


class TestRegistry:
    def test_all_sources_registered(self):
        names = get_source_names()
        assert "youtube" in names
        assert "reddit" in names
        assert "article" in names
        assert "podcast" in names

    def test_detection_order(self):
        """Article (fallback) must be last."""
        names = [cls.name for cls in SOURCE_CLASSES]
        assert names[-1] == "article"


class TestDetectSource:
    def test_youtube(self):
        s = detect_source("https://www.youtube.com/watch?v=abc123")
        assert s is not None
        assert s.name == "youtube"

    def test_reddit(self):
        s = detect_source("https://www.reddit.com/r/python/comments/abc123")
        assert s is not None
        assert s.name == "reddit"

    def test_podcast_feed(self):
        s = detect_source("https://feeds.example.com/mypodcast")
        assert s is not None
        assert s.name == "podcast"

    def test_podcast_audio(self):
        s = detect_source("https://cdn.example.com/episode.mp3")
        assert s is not None
        assert s.name == "podcast"

    def test_article_fallback(self):
        s = detect_source("https://arstechnica.com/science/2024/article/")
        assert s is not None
        assert s.name == "article"

    def test_youtube_not_article(self):
        """YouTube URLs must be detected as youtube, not article."""
        s = detect_source("https://www.youtube.com/watch?v=abc")
        assert s.name == "youtube"

    def test_reddit_not_article(self):
        """Reddit URLs must be detected as reddit, not article."""
        s = detect_source("https://www.reddit.com/r/python")
        assert s.name == "reddit"
