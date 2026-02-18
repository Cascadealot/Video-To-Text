"""Agent-facing knowledge API for CTT.

Provides high-level read/write operations on the knowledge database.
Designed for use by both human users and AI agents (Claude).
"""

from ctt import db


class Knowledge:
    """High-level interface to the CTT knowledge database."""

    def __init__(self, conn=None):
        self.conn = conn or db.get_db()

    # ------------------------------------------------------------------
    # Read operations
    # ------------------------------------------------------------------

    def search(self, query, *, k=20):
        """Hybrid search: FTS + vector similarity + connection boosting.

        Returns items sorted by combined relevance score (higher = better).
        Each result dict includes a 'score' key.
        """
        seen = {}

        # FTS results (rank is negative, lower = more relevant)
        fts_results = db.search_fts(self.conn, query, limit=k)
        for i, item in enumerate(fts_results):
            fts_score = 1.0 / (1 + i)  # position-based score
            seen[item["id"]] = {**item, "score": fts_score, "_fts": True}

        # Vector similarity results
        try:
            from ctt.embedding import embed_text
            embedding = embed_text(query)
            vec_results = db.find_similar(self.conn, embedding, k=k)
            for item in vec_results:
                distance = item.get("distance", 1.0)
                vec_score = max(0.0, 1.0 - distance)
                if item["id"] in seen:
                    seen[item["id"]]["score"] += vec_score * 0.5
                    seen[item["id"]]["_vec"] = True
                else:
                    seen[item["id"]] = {**item, "score": vec_score * 0.5, "_vec": True}
        except Exception:
            pass

        # Connection boosting: items with more edges get a small score bump
        results = list(seen.values())
        for item in results:
            edges = db.get_edges(self.conn, item["id"])
            item["connection_count"] = len(edges)
            item["score"] += len(edges) * 0.05

        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:k]

    def get_item(self, item_id):
        """Get full item with content."""
        item = db.get_item(self.conn, item_id)
        if item:
            db.log_activity(self.conn, item_id=item_id, actor="system",
                            action="viewed")
        return item

    def get_connections(self, item_id):
        """Get all edges for an item with resolved item titles.

        Returns list of dicts with edge info + connected item title/source.
        """
        edges = db.get_edges(self.conn, item_id)
        result = []
        for edge in edges:
            # Resolve the "other" item
            other_id = edge["target_id"] if edge["source_id"] == item_id else edge["source_id"]
            other = db.get_item(self.conn, other_id)
            direction = "outgoing" if edge["source_id"] == item_id else "incoming"
            result.append({
                **edge,
                "direction": direction,
                "connected_item": {
                    "id": other["id"],
                    "title": other["title"],
                    "source": other["source"],
                    "content_type": other["content_type"],
                } if other else None,
            })
        return result

    def get_activity(self, item_id=None, *, limit=50):
        """Get provenance trail for an item (or all activity)."""
        return db.get_activity(self.conn, item_id=item_id, limit=limit)

    def find_similar(self, text, *, k=10):
        """Semantic similarity search using embeddings."""
        try:
            from ctt.embedding import embed_text
            embedding = embed_text(text)
            return db.find_similar(self.conn, embedding, k=k)
        except Exception:
            return []

    def list_items(self, **kwargs):
        """List items with optional filters."""
        return db.list_items(self.conn, **kwargs)

    # ------------------------------------------------------------------
    # Write operations
    # ------------------------------------------------------------------

    def annotate(self, item_id, note, *, actor="claude"):
        """Add an annotation to an item.

        Creates an activity log entry with the note in details.
        """
        db.log_activity(
            self.conn, item_id=item_id, actor=actor, action="annotated",
            details={"note": note},
        )
        return True

    def connect(self, source_id, target_id, relation, *, reason=None,
                actor="claude", weight=1.0):
        """Create an edge between two items. Returns edge id."""
        edge_id = db.create_edge(
            self.conn,
            source_id=source_id,
            target_id=target_id,
            relation_type=relation,
            weight=weight,
            created_by=actor,
            reason=reason,
        )
        db.log_activity(
            self.conn, item_id=source_id, edge_id=edge_id,
            actor=actor, action="connected",
            details={"target_id": target_id, "relation": relation, "reason": reason},
        )
        return edge_id

    def disconnect(self, edge_id, *, actor="claude"):
        """Remove an edge and log the disconnection."""
        edge = db.get_edge(self.conn, edge_id)
        if not edge:
            return False
        # Clear FK references in activity_log before deleting
        self.conn.execute(
            "UPDATE activity_log SET edge_id = NULL WHERE edge_id = ?",
            (edge_id,))
        db.log_activity(
            self.conn, item_id=edge["source_id"],
            actor=actor, action="disconnected",
            details={"edge_id": edge_id, "target_id": edge["target_id"],
                     "relation": edge["relation_type"]},
        )
        db.delete_edge(self.conn, edge_id)
        return True

    def log_research(self, item_id, context=None):
        """Record that an item was used during research."""
        db.log_activity(
            self.conn, item_id=item_id, actor="claude", action="researched",
            details={"context": context} if context else None,
        )

    # ------------------------------------------------------------------
    # Graph data
    # ------------------------------------------------------------------

    def get_graph(self, item_id, *, depth=1):
        """Get graph data for visualization centered on an item.

        Returns dict with 'nodes' and 'edges' lists for vis-network.
        """
        nodes = {}
        seen_edges = set()
        edges_list = []
        visited = set()

        def _collect(iid, current_depth):
            if iid in visited or current_depth > depth:
                return
            visited.add(iid)
            item = db.get_item(self.conn, iid)
            if not item:
                return
            nodes[iid] = {
                "id": iid,
                "label": item["title"][:40],
                "source": item["source"],
                "group": item["source"],
            }
            if current_depth < depth:
                for edge in db.get_edges(self.conn, iid):
                    other_id = edge["target_id"] if edge["source_id"] == iid else edge["source_id"]
                    if edge["id"] not in seen_edges:
                        seen_edges.add(edge["id"])
                        edges_list.append({
                            "id": edge["id"],
                            "from": edge["source_id"],
                            "to": edge["target_id"],
                            "label": edge["relation_type"],
                            "weight": edge["weight"],
                        })
                    _collect(other_id, current_depth + 1)

        _collect(item_id, 0)
        return {"nodes": list(nodes.values()), "edges": edges_list}
