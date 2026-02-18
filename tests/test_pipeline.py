"""Tests for the CTT ingest pipeline."""

from unittest.mock import patch, MagicMock

import pytest

from ctt import db
from ctt.pipeline import Pipeline, record_ingestion
from ctt.sources.base import ContentMetadata
from ctt import config


@pytest.fixture
def conn():
    c = db.get_db(":memory:")
    yield c
    c.close()


@pytest.fixture(autouse=True)
def isolated_ctt_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CTT_DIR", tmp_path / ".ctt")
    return tmp_path / ".ctt"


def _fake_metadata():
    return ContentMetadata(
        source="youtube", source_id="vid123",
        source_url="https://www.youtube.com/watch?v=vid123",
        title="Test Video", author="Test Channel",
        content_type="transcript", duration="3:45",
    )


def _mock_source(metadata=None, content="Hello world transcript"):
    """Create a mock source that returns given metadata and content."""
    source = MagicMock()
    source.name = "youtube"
    source.detect.return_value = True
    source.get_metadata.return_value = metadata or _fake_metadata()
    source.fetch_content.return_value = content
    return source


class TestPipeline:
    @patch("ctt.embedding.embed_item_text", return_value=[0.1] * 384)
    @patch("ctt.pipeline.generate_filename", return_value="CTT-10-Test-Video.md")
    @patch("ctt.pipeline.build_markdown", return_value="# Test Video\n\ncontent")
    def test_ingest_stores_in_db(self, mock_md, mock_fn, mock_embed, conn, tmp_path):
        pipe = Pipeline(conn=conn)
        source = _mock_source()

        with patch.object(pipe, "detect_source", return_value=source):
            item = pipe.ingest(
                "https://www.youtube.com/watch?v=vid123",
                output_dir=str(tmp_path),
            )

        assert item is not None
        assert item["source"] == "youtube"
        assert item["source_id"] == "vid123"
        assert item["title"] == "Test Video"
        assert item["content"] == "Hello world transcript"

        # Verify item persisted in DB
        fetched = db.get_item(conn, item["id"])
        assert fetched is not None
        assert fetched["title"] == "Test Video"

    @patch("ctt.pipeline.generate_filename", return_value="CTT-10-Test-Video.md")
    @patch("ctt.pipeline.build_markdown", return_value="# Test Video\n\ncontent")
    def test_ingest_saves_markdown(self, mock_md, mock_fn, conn, tmp_path):
        pipe = Pipeline(conn=conn)
        source = _mock_source()

        with patch.object(pipe, "detect_source", return_value=source):
            item = pipe.ingest(
                "https://www.youtube.com/watch?v=vid123",
                output_dir=str(tmp_path),
            )

        assert item is not None
        md_file = tmp_path / "CTT-10-Test-Video.md"
        assert md_file.exists()

    @patch("ctt.pipeline.generate_filename", return_value="CTT-10-Test.md")
    @patch("ctt.pipeline.build_markdown", return_value="# Test")
    def test_ingest_logs_activity(self, mock_md, mock_fn, conn, tmp_path):
        pipe = Pipeline(conn=conn)
        source = _mock_source()

        with patch.object(pipe, "detect_source", return_value=source):
            item = pipe.ingest(
                "https://www.youtube.com/watch?v=vid123",
                output_dir=str(tmp_path),
            )

        logs = db.get_activity(conn, item_id=item["id"])
        assert len(logs) == 1
        assert logs[0]["action"] == "ingested"
        assert logs[0]["actor"] == "system"

    @patch("ctt.pipeline.generate_filename", return_value="CTT-10-Test.md")
    @patch("ctt.pipeline.build_markdown", return_value="# Test")
    def test_ingest_records_vtt_history(self, mock_md, mock_fn, conn, tmp_path):
        pipe = Pipeline(conn=conn)
        source = _mock_source()

        with patch.object(pipe, "detect_source", return_value=source):
            pipe.ingest(
                "https://www.youtube.com/watch?v=vid123",
                output_dir=str(tmp_path),
            )

        assert config.is_already_transcribed("vid123")

    def test_ingest_skips_duplicate(self, conn, tmp_path):
        # Pre-populate DB
        db.create_item(conn, source="youtube", source_id="vid123",
                       title="Existing", content_type="transcript")

        pipe = Pipeline(conn=conn)
        source = _mock_source()

        with patch.object(pipe, "detect_source", return_value=source):
            item = pipe.ingest(
                "https://www.youtube.com/watch?v=vid123",
                output_dir=str(tmp_path),
            )

        assert item["title"] == "Existing"
        source.fetch_content.assert_not_called()

    def test_ingest_no_source_handler(self, conn):
        pipe = Pipeline(conn=conn)
        with patch.object(pipe, "detect_source", return_value=None):
            result = pipe.ingest("https://example.com/unknown")
        assert result is None

    @patch("ctt.pipeline.generate_filename", return_value="CTT-10-Test.md")
    @patch("ctt.pipeline.build_markdown", return_value="# Test")
    def test_ingest_fetch_fails(self, mock_md, mock_fn, conn, tmp_path):
        pipe = Pipeline(conn=conn)
        source = _mock_source(content=None)

        with patch.object(pipe, "detect_source", return_value=source):
            result = pipe.ingest(
                "https://www.youtube.com/watch?v=vid123",
                output_dir=str(tmp_path),
            )

        assert result is None
        assert not db.item_exists(conn, "youtube", "vid123")

    @patch("ctt.pipeline.generate_filename", return_value="CTT-10-Article.md")
    @patch("ctt.pipeline.build_markdown", return_value="# Article")
    def test_ingest_non_youtube_source(self, mock_md, mock_fn, conn, tmp_path):
        """Pipeline handles non-YouTube sources."""
        pipe = Pipeline(conn=conn)
        source = MagicMock()
        source.name = "article"
        source.detect.return_value = True
        source.get_metadata.return_value = ContentMetadata(
            source="article", source_id="art1",
            source_url="https://example.com/post",
            title="Great Article", author="example.com",
            content_type="article",
        )
        source.fetch_content.return_value = "Article body text"

        with patch.object(pipe, "detect_source", return_value=source):
            item = pipe.ingest(
                "https://example.com/post",
                output_dir=str(tmp_path),
            )

        assert item is not None
        assert item["source"] == "article"
        assert item["content_type"] == "article"


class TestRecordIngestion:
    def test_records_item(self, conn):
        item = record_ingestion(
            conn=conn,
            source="youtube", source_id="rec1",
            source_url="https://youtube.com/watch?v=rec1",
            title="Recorded Video", author="Channel",
            content="Some transcript", content_type="transcript",
            file_path="/tmp/test.md", duration="2:00",
        )

        assert item is not None
        assert item["title"] == "Recorded Video"
        fetched = db.get_item_by_source(conn, "youtube", "rec1")
        assert fetched is not None

    def test_skips_existing(self, conn):
        db.create_item(conn, source="youtube", source_id="dup1",
                       title="Already Here", content_type="transcript")

        item = record_ingestion(
            conn=conn,
            source="youtube", source_id="dup1",
            source_url="https://youtube.com/watch?v=dup1",
            title="Duplicate", author="Ch", content="text",
            content_type="transcript",
        )

        assert item["title"] == "Already Here"

    def test_logs_activity(self, conn):
        item = record_ingestion(
            conn=conn,
            source="youtube", source_id="log1",
            source_url="https://youtube.com/watch?v=log1",
            title="Logged Video", author="Ch", content="text",
            content_type="transcript",
        )

        logs = db.get_activity(conn, item_id=item["id"])
        assert any(l["action"] == "ingested" for l in logs)


class TestEmbedAndConnect:
    @patch("ctt.embedding.embed_item_text", return_value=[0.5] * 384)
    @patch("ctt.pipeline.generate_filename", return_value="CTT-10-A.md")
    @patch("ctt.pipeline.build_markdown", return_value="# A")
    def test_creates_similarity_edges(self, mock_md, mock_fn, mock_embed, conn, tmp_path):
        """When two items have identical embeddings, a similarity edge is created."""
        pipe = Pipeline(conn=conn)

        fake_vec = [0.5] * db.EMBEDDING_DIMS

        # Insert first item directly in DB with embedding
        item_a = db.create_item(conn, source="youtube", source_id="a",
                                title="First", content="text",
                                content_type="transcript")
        if db.has_vec_support(conn):
            db.store_embedding(conn, item_a["id"], fake_vec)

        # Ingest second item through pipeline
        source = MagicMock()
        source.name = "youtube"
        source.get_metadata.return_value = ContentMetadata(
            source="youtube", source_id="b",
            source_url="https://youtube.com/watch?v=b",
            title="Second", author="Ch", content_type="transcript",
        )
        source.fetch_content.return_value = "text"

        with patch.object(pipe, "detect_source", return_value=source):
            item_b = pipe.ingest(
                "https://youtube.com/watch?v=b",
                output_dir=str(tmp_path),
            )

        if item_b and db.has_vec_support(conn):
            edges = db.get_edges(conn, item_b["id"])
            similar_edges = [e for e in edges if e["relation_type"] == "similar"]
            assert len(similar_edges) >= 1

    @patch("ctt.embedding.embed_item_text", return_value=[0.5] * 384)
    @patch("ctt.pipeline.generate_filename", return_value="CTT-10-Cross.md")
    @patch("ctt.pipeline.build_markdown", return_value="# Cross")
    def test_cross_source_similarity(self, mock_md, mock_fn, mock_embed, conn, tmp_path):
        """Items from different sources can be connected by similarity."""
        pipe = Pipeline(conn=conn)

        fake_vec = [0.5] * db.EMBEDDING_DIMS

        # Insert a YouTube item with embedding
        yt_item = db.create_item(conn, source="youtube", source_id="yt1",
                                 title="ML Tutorial", content="machine learning",
                                 content_type="transcript")
        if db.has_vec_support(conn):
            db.store_embedding(conn, yt_item["id"], fake_vec)

        # Ingest an article with the same embedding
        source = MagicMock()
        source.name = "article"
        source.get_metadata.return_value = ContentMetadata(
            source="article", source_id="art1",
            source_url="https://example.com/ml-article",
            title="ML Article", author="example.com", content_type="article",
        )
        source.fetch_content.return_value = "machine learning article"

        with patch.object(pipe, "detect_source", return_value=source):
            art_item = pipe.ingest(
                "https://example.com/ml-article",
                output_dir=str(tmp_path),
            )

        if art_item and db.has_vec_support(conn):
            edges = db.get_edges(conn, art_item["id"])
            similar_edges = [e for e in edges if e["relation_type"] == "similar"]
            assert len(similar_edges) >= 1
            # Verify it connects to the YouTube item
            connected_ids = {e["source_id"] for e in similar_edges} | {e["target_id"] for e in similar_edges}
            assert yt_item["id"] in connected_ids
