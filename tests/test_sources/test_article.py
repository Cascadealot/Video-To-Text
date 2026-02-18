"""Tests for the Article content source plugin."""

from unittest.mock import patch, MagicMock

import pytest

from ctt.sources.article import ArticleSource, _domain_from_url, _url_to_id
from ctt.sources.base import ContentMetadata


@pytest.fixture
def source():
    return ArticleSource()


class TestDetect:
    def test_http_url(self, source):
        assert source.detect("http://example.com/article")

    def test_https_url(self, source):
        assert source.detect("https://example.com/blog/post")

    def test_non_http(self, source):
        assert not source.detect("ftp://example.com/file")

    def test_no_scheme(self, source):
        assert not source.detect("example.com/article")

    def test_various_sites(self, source):
        assert source.detect("https://arstechnica.com/science/2024/article/")
        assert source.detect("https://blog.example.org/my-post")
        assert source.detect("https://medium.com/@user/some-article-abc123")


class TestGetMetadata:
    @patch("trafilatura.extract_metadata")
    @patch("trafilatura.fetch_url")
    def test_returns_metadata(self, mock_fetch, mock_meta, source):
        mock_fetch.return_value = "<html><body>content</body></html>"
        mock_meta_obj = MagicMock()
        mock_meta_obj.title = "Test Article"
        mock_meta_obj.author = "John Doe"
        mock_meta_obj.sitename = "Example Blog"
        mock_meta.return_value = mock_meta_obj

        meta = source.get_metadata("https://example.com/article")
        assert isinstance(meta, ContentMetadata)
        assert meta.source == "article"
        assert meta.title == "Test Article"
        assert meta.author == "John Doe"
        assert meta.content_type == "article"

    @patch("trafilatura.extract_metadata")
    @patch("trafilatura.fetch_url")
    def test_missing_metadata_falls_back(self, mock_fetch, mock_meta, source):
        mock_fetch.return_value = None
        meta = source.get_metadata("https://example.com/page")
        assert meta.title == "Untitled"
        assert meta.author == "example.com"


class TestFetchContent:
    @patch("trafilatura.extract")
    @patch("trafilatura.fetch_url")
    def test_extracts_article(self, mock_fetch, mock_extract, source):
        mock_fetch.return_value = "<html><body><article>Article body text</article></body></html>"
        mock_extract.return_value = "Article body text"
        content = source.fetch_content("https://example.com/article", "/tmp")
        assert content == "Article body text"

    @patch("trafilatura.fetch_url")
    def test_fetch_failure(self, mock_fetch, source):
        mock_fetch.return_value = None
        content = source.fetch_content("https://example.com/bad", "/tmp")
        assert content is None

    @patch("trafilatura.extract")
    @patch("trafilatura.fetch_url")
    def test_empty_extraction(self, mock_fetch, mock_extract, source):
        mock_fetch.return_value = "<html></html>"
        mock_extract.return_value = None
        content = source.fetch_content("https://example.com/empty", "/tmp")
        assert content is None


class TestListCollection:
    def test_always_none(self, source):
        assert source.list_collection("https://example.com/") is None


class TestSearch:
    def test_always_empty(self, source):
        assert source.search("test query") == []


class TestHelpers:
    def test_domain_from_url(self):
        assert _domain_from_url("https://www.example.com/page") == "example.com"
        assert _domain_from_url("https://blog.site.org/post") == "blog.site.org"
        assert _domain_from_url("invalid") == "unknown"

    def test_url_to_id(self):
        id1 = _url_to_id("https://example.com/a")
        id2 = _url_to_id("https://example.com/b")
        assert len(id1) == 16
        assert id1 != id2
        # Deterministic
        assert _url_to_id("https://example.com/a") == id1
