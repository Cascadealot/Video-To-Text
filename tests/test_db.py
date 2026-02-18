"""Tests for the CTT knowledge database."""

import json

import pytest

from ctt import db


@pytest.fixture
def conn():
    """In-memory database for each test."""
    c = db.get_db(":memory:")
    yield c
    c.close()


# --- Schema ---

class TestSchema:
    def test_tables_created(self, conn):
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()}
        assert "items" in tables
        assert "edges" in tables
        assert "activity_log" in tables

    def test_fts_table_created(self, conn):
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()}
        assert "items_fts" in tables

    def test_idempotent_init(self, conn):
        db._init_schema(conn)
        db._init_schema(conn)
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
        assert len(tables) > 0


# --- Items CRUD ---

class TestItems:
    def test_create_and_get(self, conn):
        item = db.create_item(
            conn, source="youtube", source_id="abc123",
            source_url="https://youtube.com/watch?v=abc123",
            title="Test Video", author="Test Channel",
            content="Hello world transcript", content_type="transcript",
        )
        assert item["id"]
        assert item["source"] == "youtube"
        assert item["title"] == "Test Video"
        assert item["content"] == "Hello world transcript"
        assert item["content_hash"] is not None

        fetched = db.get_item(conn, item["id"])
        assert fetched["title"] == "Test Video"

    def test_get_nonexistent(self, conn):
        assert db.get_item(conn, "no-such-id") is None

    def test_get_by_source(self, conn):
        db.create_item(
            conn, source="youtube", source_id="vid1",
            title="Video One", content_type="transcript",
        )
        item = db.get_item_by_source(conn, "youtube", "vid1")
        assert item is not None
        assert item["title"] == "Video One"

    def test_get_by_source_miss(self, conn):
        assert db.get_item_by_source(conn, "youtube", "nope") is None

    def test_item_exists(self, conn):
        db.create_item(
            conn, source="youtube", source_id="vid1",
            title="Video", content_type="transcript",
        )
        assert db.item_exists(conn, "youtube", "vid1")
        assert not db.item_exists(conn, "youtube", "vid2")

    def test_unique_source_constraint(self, conn):
        db.create_item(
            conn, source="youtube", source_id="vid1",
            title="First", content_type="transcript",
        )
        with pytest.raises(Exception):
            db.create_item(
                conn, source="youtube", source_id="vid1",
                title="Duplicate", content_type="transcript",
            )

    def test_update_item(self, conn):
        item = db.create_item(
            conn, source="youtube", source_id="vid1",
            title="Original", content_type="transcript",
        )
        updated = db.update_item(conn, item["id"], title="Renamed")
        assert updated["title"] == "Renamed"

    def test_update_content_rehashes(self, conn):
        item = db.create_item(
            conn, source="youtube", source_id="vid1",
            title="Video", content="old text", content_type="transcript",
        )
        old_hash = item["content_hash"]
        updated = db.update_item(conn, item["id"], content="new text")
        assert updated["content_hash"] != old_hash

    def test_update_ignores_invalid_fields(self, conn):
        item = db.create_item(
            conn, source="youtube", source_id="vid1",
            title="Video", content_type="transcript",
        )
        updated = db.update_item(conn, item["id"], id="hacked", source="evil")
        assert updated["id"] == item["id"]
        assert updated["source"] == "youtube"

    def test_delete_item(self, conn):
        item = db.create_item(
            conn, source="youtube", source_id="vid1",
            title="Video", content_type="transcript",
        )
        db.delete_item(conn, item["id"])
        assert db.get_item(conn, item["id"]) is None

    def test_list_items(self, conn):
        db.create_item(conn, source="youtube", source_id="v1",
                       title="A", content_type="transcript")
        db.create_item(conn, source="reddit", source_id="r1",
                       title="B", content_type="thread")
        db.create_item(conn, source="youtube", source_id="v2",
                       title="C", content_type="transcript")
        assert len(db.list_items(conn)) == 3
        assert len(db.list_items(conn, source="youtube")) == 2
        assert len(db.list_items(conn, content_type="thread")) == 1

    def test_list_items_pagination(self, conn):
        for i in range(5):
            db.create_item(conn, source="youtube", source_id=f"v{i}",
                           title=f"Video {i}", content_type="transcript")
        page1 = db.list_items(conn, limit=2, offset=0)
        page2 = db.list_items(conn, limit=2, offset=2)
        assert len(page1) == 2
        assert len(page2) == 2
        assert page1[0]["id"] != page2[0]["id"]

    def test_metadata_stored_as_json(self, conn):
        item = db.create_item(
            conn, source="youtube", source_id="vid1", title="Video",
            content_type="transcript", metadata={"tags": ["ai", "ml"]},
        )
        assert item["metadata"] == {"tags": ["ai", "ml"]}

    def test_content_hash_dedup(self, conn):
        item1 = db.create_item(
            conn, source="youtube", source_id="v1",
            title="A", content="Same content", content_type="transcript",
        )
        item2 = db.create_item(
            conn, source="reddit", source_id="r1",
            title="B", content="Same content", content_type="thread",
        )
        assert item1["content_hash"] == item2["content_hash"]

    def test_null_content_hash(self, conn):
        item = db.create_item(
            conn, source="youtube", source_id="v1",
            title="No Content", content_type="transcript",
        )
        assert item["content_hash"] is None


# --- Edges ---

class TestEdges:
    def _two_items(self, conn):
        a = db.create_item(conn, source="youtube", source_id="a",
                           title="Item A", content_type="transcript")
        b = db.create_item(conn, source="youtube", source_id="b",
                           title="Item B", content_type="transcript")
        return a, b

    def test_create_and_get(self, conn):
        a, b = self._two_items(conn)
        edge_id = db.create_edge(
            conn, source_id=a["id"], target_id=b["id"],
            relation_type="references", created_by="user",
            reason="A cites B",
        )
        assert isinstance(edge_id, int)
        edge = db.get_edge(conn, edge_id)
        assert edge["relation_type"] == "references"
        assert edge["reason"] == "A cites B"

    def test_invalid_relation_type(self, conn):
        a, b = self._two_items(conn)
        with pytest.raises(ValueError, match="Invalid relation_type"):
            db.create_edge(conn, source_id=a["id"], target_id=b["id"],
                           relation_type="bogus", created_by="user")

    def test_get_edges_for_item(self, conn):
        a, b = self._two_items(conn)
        db.create_edge(conn, source_id=a["id"], target_id=b["id"],
                       relation_type="references", created_by="user")
        edges_a = db.get_edges(conn, a["id"])
        edges_b = db.get_edges(conn, b["id"])
        assert len(edges_a) == 1
        assert len(edges_b) == 1  # same edge, b is target

    def test_delete_edge(self, conn):
        a, b = self._two_items(conn)
        edge_id = db.create_edge(conn, source_id=a["id"], target_id=b["id"],
                                 relation_type="similar", created_by="auto")
        db.delete_edge(conn, edge_id)
        assert db.get_edge(conn, edge_id) is None

    def test_edge_weight(self, conn):
        a, b = self._two_items(conn)
        edge_id = db.create_edge(conn, source_id=a["id"], target_id=b["id"],
                                 relation_type="similar", weight=0.92,
                                 created_by="auto")
        edge = db.get_edge(conn, edge_id)
        assert edge["weight"] == pytest.approx(0.92)

    def test_delete_item_cascades_edges(self, conn):
        a, b = self._two_items(conn)
        edge_id = db.create_edge(conn, source_id=a["id"], target_id=b["id"],
                                 relation_type="similar", created_by="auto")
        db.delete_item(conn, a["id"])
        assert db.get_edge(conn, edge_id) is None


# --- Activity Log ---

class TestActivityLog:
    def test_log_and_retrieve(self, conn):
        item = db.create_item(conn, source="youtube", source_id="v1",
                              title="Video", content_type="transcript")
        db.log_activity(conn, item_id=item["id"], actor="system",
                        action="ingested", details={"source_url": "http://x"})
        logs = db.get_activity(conn, item_id=item["id"])
        assert len(logs) == 1
        assert logs[0]["action"] == "ingested"
        assert logs[0]["details"] == {"source_url": "http://x"}

    def test_invalid_action(self, conn):
        with pytest.raises(ValueError, match="Invalid action"):
            db.log_activity(conn, actor="user", action="bogus_action")

    def test_filter_by_action(self, conn):
        item = db.create_item(conn, source="youtube", source_id="v1",
                              title="Video", content_type="transcript")
        db.log_activity(conn, item_id=item["id"], actor="system",
                        action="ingested")
        db.log_activity(conn, item_id=item["id"], actor="user",
                        action="viewed")
        db.log_activity(conn, item_id=item["id"], actor="claude",
                        action="annotated")
        assert len(db.get_activity(conn, action="viewed")) == 1
        assert len(db.get_activity(conn, item_id=item["id"])) == 3

    def test_activity_limit(self, conn):
        item = db.create_item(conn, source="youtube", source_id="v1",
                              title="Video", content_type="transcript")
        for _ in range(10):
            db.log_activity(conn, item_id=item["id"], actor="user",
                            action="viewed")
        assert len(db.get_activity(conn, item_id=item["id"], limit=3)) == 3

    def test_delete_item_cascades_activity(self, conn):
        item = db.create_item(conn, source="youtube", source_id="v1",
                              title="Video", content_type="transcript")
        db.log_activity(conn, item_id=item["id"], actor="system",
                        action="ingested")
        db.delete_item(conn, item["id"])
        assert len(db.get_activity(conn, item_id=item["id"])) == 0


# --- Full-Text Search ---

class TestFTS:
    def test_basic_search(self, conn):
        db.create_item(
            conn, source="youtube", source_id="v1", title="Machine Learning Basics",
            content="Neural networks are fundamental to deep learning",
            content_type="transcript",
        )
        db.create_item(
            conn, source="youtube", source_id="v2", title="Cooking Tips",
            content="How to make the perfect pasta",
            content_type="transcript",
        )
        results = db.search_fts(conn, "neural networks")
        assert len(results) == 1
        assert results[0]["title"] == "Machine Learning Basics"

    def test_search_title(self, conn):
        db.create_item(
            conn, source="youtube", source_id="v1",
            title="Python Tutorial for Beginners",
            content="print hello world", content_type="transcript",
        )
        results = db.search_fts(conn, "Python Tutorial")
        assert len(results) == 1

    def test_search_author(self, conn):
        db.create_item(
            conn, source="youtube", source_id="v1", title="Video",
            author="TechGuru", content="stuff", content_type="transcript",
        )
        results = db.search_fts(conn, "TechGuru")
        assert len(results) == 1

    def test_search_no_results(self, conn):
        db.create_item(
            conn, source="youtube", source_id="v1", title="Video",
            content="Hello world", content_type="transcript",
        )
        assert db.search_fts(conn, "nonexistent query xyz") == []

    def test_search_limit(self, conn):
        for i in range(10):
            db.create_item(
                conn, source="youtube", source_id=f"v{i}",
                title=f"Python Video {i}", content="Python code",
                content_type="transcript",
            )
        results = db.search_fts(conn, "Python", limit=3)
        assert len(results) == 3

    def test_fts_updates_on_item_update(self, conn):
        item = db.create_item(
            conn, source="youtube", source_id="v1", title="Old Title",
            content="old content", content_type="transcript",
        )
        assert len(db.search_fts(conn, "Old Title")) == 1
        db.update_item(conn, item["id"], title="New Title", content="new content")
        assert db.search_fts(conn, "Old Title") == []
        assert len(db.search_fts(conn, "New Title")) == 1

    def test_fts_cleans_up_on_delete(self, conn):
        item = db.create_item(
            conn, source="youtube", source_id="v1", title="Deletable",
            content="some content", content_type="transcript",
        )
        assert len(db.search_fts(conn, "Deletable")) == 1
        db.delete_item(conn, item["id"])
        assert db.search_fts(conn, "Deletable") == []


# --- Embeddings ---

class TestEmbeddings:
    def test_vec_not_available_raises(self, conn):
        if db.has_vec_support(conn):
            pytest.skip("sqlite-vec is available, skip negative test")
        with pytest.raises(RuntimeError, match="sqlite-vec"):
            db.store_embedding(conn, "fake-id", [0.0] * db.EMBEDDING_DIMS)

    def test_store_and_find(self, conn):
        if not db.has_vec_support(conn):
            pytest.skip("sqlite-vec not available")
        item = db.create_item(
            conn, source="youtube", source_id="v1",
            title="Video", content_type="transcript",
        )
        embedding = [1.0] + [0.0] * (db.EMBEDDING_DIMS - 1)
        db.store_embedding(conn, item["id"], embedding)
        results = db.find_similar(conn, embedding, k=5)
        assert len(results) >= 1
        assert results[0]["id"] == item["id"]
