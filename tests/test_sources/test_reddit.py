"""Tests for the Reddit content source plugin."""

import json
from unittest.mock import patch, MagicMock

import pytest

from ctt.sources.reddit import RedditSource, _clean_text, _extract_comments
from ctt.sources.base import ContentMetadata


@pytest.fixture
def source():
    return RedditSource()


def _mock_reddit_json():
    """Minimal Reddit JSON API response for a post with comments."""
    return [
        {
            "data": {
                "children": [{
                    "data": {
                        "id": "abc123",
                        "title": "Test Reddit Post",
                        "author": "testuser",
                        "subreddit": "python",
                        "selftext": "This is the post body.",
                        "score": 42,
                        "num_comments": 3,
                        "permalink": "/r/python/comments/abc123/test_post/",
                    }
                }]
            }
        },
        {
            "data": {
                "children": [
                    {
                        "kind": "t1",
                        "data": {
                            "author": "commenter1",
                            "body": "Great post!",
                            "score": 10,
                            "replies": "",
                        }
                    },
                    {
                        "kind": "t1",
                        "data": {
                            "author": "commenter2",
                            "body": "I agree.",
                            "score": 5,
                            "replies": "",
                        }
                    },
                ]
            }
        },
    ]


def _mock_subreddit_json():
    """Minimal subreddit listing response."""
    return {
        "data": {
            "children": [
                {
                    "kind": "t3",
                    "data": {
                        "id": "post1",
                        "title": "First Post",
                        "subreddit": "python",
                        "permalink": "/r/python/comments/post1/first/",
                        "score": 100,
                        "num_comments": 20,
                    }
                },
                {
                    "kind": "t3",
                    "data": {
                        "id": "post2",
                        "title": "Second Post",
                        "subreddit": "python",
                        "permalink": "/r/python/comments/post2/second/",
                        "score": 50,
                        "num_comments": 5,
                    }
                },
            ]
        }
    }


class TestDetect:
    def test_reddit_url(self, source):
        assert source.detect("https://www.reddit.com/r/python/comments/abc123")

    def test_old_reddit(self, source):
        assert source.detect("https://old.reddit.com/r/python/comments/abc123")

    def test_np_reddit(self, source):
        assert source.detect("https://np.reddit.com/r/python/comments/abc123")

    def test_subreddit(self, source):
        assert source.detect("https://www.reddit.com/r/python/")

    def test_non_reddit(self, source):
        assert not source.detect("https://www.youtube.com/watch?v=abc")

    def test_non_reddit_article(self, source):
        assert not source.detect("https://example.com/article")


class TestGetMetadata:
    @patch("ctt.sources.reddit._fetch_json")
    def test_returns_content_metadata(self, mock_fetch, source):
        mock_fetch.return_value = _mock_reddit_json()
        meta = source.get_metadata("https://www.reddit.com/r/python/comments/abc123")
        assert isinstance(meta, ContentMetadata)
        assert meta.source == "reddit"
        assert meta.source_id == "abc123"
        assert meta.title == "Test Reddit Post"
        assert meta.author == "r/python"
        assert meta.content_type == "thread"
        assert meta.metadata["subreddit"] == "python"
        assert meta.metadata["score"] == 42


class TestFetchContent:
    @patch("ctt.sources.reddit._fetch_json")
    def test_fetches_post_and_comments(self, mock_fetch, source):
        mock_fetch.return_value = _mock_reddit_json()
        content = source.fetch_content("https://reddit.com/r/python/comments/abc123", "/tmp")
        assert content is not None
        assert "Test Reddit Post" in content
        assert "This is the post body" in content
        assert "Great post!" in content
        assert "commenter1" in content

    @patch("ctt.sources.reddit._fetch_json", side_effect=Exception("Network error"))
    def test_fetch_failure(self, mock_fetch, source):
        content = source.fetch_content("https://reddit.com/r/python/comments/bad", "/tmp")
        assert content is None


class TestListCollection:
    @patch("ctt.sources.reddit._fetch_json")
    def test_subreddit_listing(self, mock_fetch, source):
        mock_fetch.return_value = _mock_subreddit_json()
        result = source.list_collection("https://www.reddit.com/r/python/")
        assert result is not None
        assert len(result) == 2
        assert result[0].title == "First Post"
        assert result[1].source_id == "post2"

    @patch("ctt.sources.reddit._fetch_json")
    def test_individual_post_returns_none(self, mock_fetch, source):
        """Individual posts aren't collections."""
        result = source.list_collection("https://reddit.com/r/python/comments/abc123")
        assert result is None


class TestHelpers:
    def test_clean_text(self):
        assert _clean_text("Hello &amp;#x200B; World") == "Hello  World"
        assert _clean_text("Hello &#x200B; World") == "Hello  World"
        assert _clean_text("Line1\n\n\n\nLine2") == "Line1\n\nLine2"
        assert _clean_text(None) == ""
        assert _clean_text("") == ""

    def test_extract_comments_empty(self):
        assert _extract_comments({}) == []
        assert _extract_comments("not a dict") == []
