"""Tests for the CTT Knowledge agent-facing API."""

from unittest.mock import patch

import pytest

from ctt import db
from ctt.knowledge import Knowledge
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


@pytest.fixture
def kb(conn):
    return Knowledge(conn=conn)


def _insert_item(conn, **kwargs):
    defaults = dict(
        source="youtube", source_id="v1", title="Test Video",
        content="Some transcript content about machine learning",
        content_type="transcript",
    )
    defaults.update(kwargs)
    return db.create_item(conn, **defaults)


class TestSearch:
    def test_fts_search(self, kb, conn):
        _insert_item(conn, title="Python Tutorial", content="Learn Python programming")
        _insert_item(conn, source_id="v2", title="Rust Guide", content="Learn Rust systems")

        results = kb.search("Python")
        assert len(results) >= 1
        assert results[0]["title"] == "Python Tutorial"

    def test_search_empty(self, kb):
        results = kb.search("nonexistent")
        assert results == []

    def test_search_connection_boost(self, kb, conn):
        item_a = _insert_item(conn, source_id="a", title="Connected Item", content="topic A")
        item_b = _insert_item(conn, source_id="b", title="Lonely Item", content="topic B")
        # Create edges for item_a
        db.create_edge(conn, source_id=item_a["id"], target_id=item_b["id"],
                       relation_type="similar")
        results = kb.search("topic")
        # item_a should get connection boost
        scores = {r["id"]: r["score"] for r in results}
        assert scores[item_a["id"]] > scores[item_b["id"]]


class TestGetItem:
    def test_get_existing(self, kb, conn):
        item = _insert_item(conn)
        result = kb.get_item(item["id"])
        assert result is not None
        assert result["title"] == "Test Video"

    def test_get_logs_view(self, kb, conn):
        item = _insert_item(conn)
        kb.get_item(item["id"])
        logs = db.get_activity(conn, item_id=item["id"])
        assert any(l["action"] == "viewed" for l in logs)

    def test_get_nonexistent(self, kb):
        result = kb.get_item("nonexistent-id")
        assert result is None


class TestGetConnections:
    def test_empty_connections(self, kb, conn):
        item = _insert_item(conn)
        conns = kb.get_connections(item["id"])
        assert conns == []

    def test_outgoing_connection(self, kb, conn):
        item_a = _insert_item(conn, source_id="a", title="Item A")
        item_b = _insert_item(conn, source_id="b", title="Item B")
        db.create_edge(conn, source_id=item_a["id"], target_id=item_b["id"],
                       relation_type="references")

        conns = kb.get_connections(item_a["id"])
        assert len(conns) == 1
        assert conns[0]["direction"] == "outgoing"
        assert conns[0]["connected_item"]["title"] == "Item B"

    def test_incoming_connection(self, kb, conn):
        item_a = _insert_item(conn, source_id="a", title="Item A")
        item_b = _insert_item(conn, source_id="b", title="Item B")
        db.create_edge(conn, source_id=item_a["id"], target_id=item_b["id"],
                       relation_type="references")

        conns = kb.get_connections(item_b["id"])
        assert len(conns) == 1
        assert conns[0]["direction"] == "incoming"
        assert conns[0]["connected_item"]["title"] == "Item A"


class TestActivity:
    def test_get_activity_for_item(self, kb, conn):
        item = _insert_item(conn)
        db.log_activity(conn, item_id=item["id"], actor="test", action="ingested")
        logs = kb.get_activity(item["id"])
        assert len(logs) == 1
        assert logs[0]["action"] == "ingested"

    def test_get_all_activity(self, kb, conn):
        item = _insert_item(conn)
        db.log_activity(conn, item_id=item["id"], actor="test", action="ingested")
        logs = kb.get_activity()
        assert len(logs) >= 1


class TestAnnotate:
    def test_annotate_item(self, kb, conn):
        item = _insert_item(conn)
        result = kb.annotate(item["id"], "This is interesting")
        assert result is True

        logs = db.get_activity(conn, item_id=item["id"])
        annotated = [l for l in logs if l["action"] == "annotated"]
        assert len(annotated) == 1
        assert annotated[0]["details"]["note"] == "This is interesting"
        assert annotated[0]["actor"] == "claude"

    def test_annotate_custom_actor(self, kb, conn):
        item = _insert_item(conn)
        kb.annotate(item["id"], "User note", actor="user")
        logs = db.get_activity(conn, item_id=item["id"])
        assert any(l["actor"] == "user" for l in logs)


class TestConnect:
    def test_connect_items(self, kb, conn):
        item_a = _insert_item(conn, source_id="a", title="Item A")
        item_b = _insert_item(conn, source_id="b", title="Item B")

        edge_id = kb.connect(item_a["id"], item_b["id"], "references",
                             reason="A cites B")
        assert edge_id is not None

        edges = db.get_edges(conn, item_a["id"])
        assert len(edges) == 1
        assert edges[0]["relation_type"] == "references"
        assert edges[0]["reason"] == "A cites B"

    def test_connect_logs_activity(self, kb, conn):
        item_a = _insert_item(conn, source_id="a")
        item_b = _insert_item(conn, source_id="b")
        kb.connect(item_a["id"], item_b["id"], "similar")

        logs = db.get_activity(conn, item_id=item_a["id"])
        assert any(l["action"] == "connected" for l in logs)


class TestDisconnect:
    def test_disconnect_edge(self, kb, conn):
        item_a = _insert_item(conn, source_id="a")
        item_b = _insert_item(conn, source_id="b")
        edge_id = db.create_edge(conn, source_id=item_a["id"],
                                 target_id=item_b["id"],
                                 relation_type="similar")

        result = kb.disconnect(edge_id)
        assert result is True
        assert db.get_edge(conn, edge_id) is None

    def test_disconnect_nonexistent(self, kb):
        result = kb.disconnect(99999)
        assert result is False


class TestLogResearch:
    def test_log_research(self, kb, conn):
        item = _insert_item(conn)
        kb.log_research(item["id"], context="Answering user question")

        logs = db.get_activity(conn, item_id=item["id"])
        researched = [l for l in logs if l["action"] == "researched"]
        assert len(researched) == 1
        assert researched[0]["details"]["context"] == "Answering user question"


class TestListItems:
    def test_list_all(self, kb, conn):
        _insert_item(conn, source_id="a")
        _insert_item(conn, source_id="b")
        items = kb.list_items()
        assert len(items) == 2

    def test_list_filtered(self, kb, conn):
        _insert_item(conn, source_id="a", source="youtube")
        _insert_item(conn, source_id="b", source="reddit", content_type="thread")
        items = kb.list_items(source="reddit")
        assert len(items) == 1
        assert items[0]["source"] == "reddit"


class TestFindSimilar:
    @patch("ctt.embedding.embed_text", return_value=[0.5] * 384)
    def test_find_similar_no_vec(self, mock_embed, kb):
        """Without sqlite-vec, returns empty list gracefully."""
        results = kb.find_similar("test query")
        # May return empty list if vec not available
        assert isinstance(results, list)


class TestGetGraph:
    def test_graph_single_node(self, kb, conn):
        item = _insert_item(conn)
        graph = kb.get_graph(item["id"])
        assert len(graph["nodes"]) == 1
        assert graph["nodes"][0]["id"] == item["id"]
        assert graph["edges"] == []

    def test_graph_with_connections(self, kb, conn):
        item_a = _insert_item(conn, source_id="a", title="Item A")
        item_b = _insert_item(conn, source_id="b", title="Item B")
        db.create_edge(conn, source_id=item_a["id"], target_id=item_b["id"],
                       relation_type="references")

        graph = kb.get_graph(item_a["id"], depth=2)
        assert len(graph["nodes"]) == 2
        assert len(graph["edges"]) == 1

    def test_graph_nonexistent(self, kb):
        graph = kb.get_graph("nonexistent-id")
        assert graph["nodes"] == []
        assert graph["edges"] == []
