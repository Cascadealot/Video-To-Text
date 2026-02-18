"""Knowledge database for CTT.

Single SQLite file at ~/.ctt/knowledge.db with:
  items            -- ingested content
  item_embeddings  -- vector embeddings (sqlite-vec)
  edges            -- connections between items
  activity_log     -- provenance tracking
  items_fts        -- full-text search index
"""

import json
import sqlite3
import uuid
from hashlib import sha256
from pathlib import Path

CTT_DIR = Path.home() / ".ctt"

EMBEDDING_DIMS = 384  # all-MiniLM-L6-v2 default

VALID_RELATION_TYPES = frozenset({
    "references", "contradicts", "extends", "similar",
    "same_topic", "same_author", "response_to", "derived_from", "user_linked",
})

VALID_ACTIONS = frozenset({
    "ingested", "viewed", "searched", "annotated", "connected",
    "disconnected", "re_transcribed", "summarized", "researched",
})


# ---------------------------------------------------------------------------
# Connection & schema
# ---------------------------------------------------------------------------

def _try_load_vec(conn):
    """Attempt to load sqlite-vec extension. Returns True on success."""
    try:
        import sqlite_vec
        conn.enable_load_extension(True)
        sqlite_vec.load(conn)
        conn.enable_load_extension(False)
        return True
    except Exception:
        return False


def get_db(db_path=None):
    """Open a database connection and ensure the schema exists.

    Args:
        db_path: Path to the database file.  Defaults to ~/.ctt/knowledge.db.
                 Use ":memory:" for in-memory testing.

    Returns:
        A sqlite3.Connection with row_factory=sqlite3.Row.
    """
    if db_path is None:
        CTT_DIR.mkdir(parents=True, exist_ok=True)
        db_path = CTT_DIR / "knowledge.db"

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")

    has_vec = _try_load_vec(conn)
    _init_schema(conn, has_vec=has_vec)
    return conn


def _init_schema(conn, *, has_vec=False):
    """Create tables, indices, triggers if they don't already exist."""
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS items (
            id TEXT PRIMARY KEY,
            source TEXT NOT NULL,
            source_id TEXT,
            source_url TEXT,
            title TEXT NOT NULL,
            author TEXT,
            content TEXT,
            content_type TEXT NOT NULL,
            content_hash TEXT,
            file_path TEXT,
            duration TEXT,
            metadata JSON,
            created_at TEXT DEFAULT (datetime('now')),
            updated_at TEXT DEFAULT (datetime('now')),
            UNIQUE(source, source_id)
        );

        CREATE TABLE IF NOT EXISTS edges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_id TEXT NOT NULL REFERENCES items(id),
            target_id TEXT NOT NULL REFERENCES items(id),
            relation_type TEXT NOT NULL,
            weight REAL DEFAULT 1.0,
            created_by TEXT NOT NULL,
            reason TEXT,
            metadata JSON,
            created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_edges_source ON edges(source_id);
        CREATE INDEX IF NOT EXISTS idx_edges_target ON edges(target_id);
        CREATE INDEX IF NOT EXISTS idx_edges_type ON edges(relation_type);

        CREATE TABLE IF NOT EXISTS activity_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id TEXT REFERENCES items(id),
            edge_id INTEGER REFERENCES edges(id),
            actor TEXT NOT NULL,
            action TEXT NOT NULL,
            details JSON,
            created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_activity_item ON activity_log(item_id);
        CREATE INDEX IF NOT EXISTS idx_activity_action ON activity_log(action);
    """)

    # FTS5 virtual table + sync triggers
    conn.executescript("""
        CREATE VIRTUAL TABLE IF NOT EXISTS items_fts USING fts5(
            title, content, author,
            content='items', content_rowid='rowid'
        );

        CREATE TRIGGER IF NOT EXISTS items_fts_ai AFTER INSERT ON items BEGIN
            INSERT INTO items_fts(rowid, title, content, author)
            VALUES (new.rowid, new.title, new.content, new.author);
        END;

        CREATE TRIGGER IF NOT EXISTS items_fts_ad AFTER DELETE ON items BEGIN
            INSERT INTO items_fts(items_fts, rowid, title, content, author)
            VALUES ('delete', old.rowid, old.title, old.content, old.author);
        END;

        CREATE TRIGGER IF NOT EXISTS items_fts_au AFTER UPDATE ON items BEGIN
            INSERT INTO items_fts(items_fts, rowid, title, content, author)
            VALUES ('delete', old.rowid, old.title, old.content, old.author);
            INSERT INTO items_fts(rowid, title, content, author)
            VALUES (new.rowid, new.title, new.content, new.author);
        END;
    """)

    if has_vec:
        conn.execute(
            f"CREATE VIRTUAL TABLE IF NOT EXISTS item_embeddings "
            f"USING vec0(id TEXT PRIMARY KEY, embedding float[{EMBEDDING_DIMS}])"
        )

    conn.commit()


def has_vec_support(conn):
    """Check whether this connection has sqlite-vec loaded."""
    try:
        conn.execute("SELECT vec_version()")
        return True
    except sqlite3.OperationalError:
        return False


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _row_to_dict(row):
    """Convert a sqlite3.Row to a plain dict, parsing JSON fields."""
    if row is None:
        return None
    d = dict(row)
    if "metadata" in d and isinstance(d["metadata"], str):
        d["metadata"] = json.loads(d["metadata"])
    if "details" in d and isinstance(d["details"], str):
        d["details"] = json.loads(d["details"])
    return d


def _content_hash(content):
    """SHA-256 hex digest of content string."""
    if content is None:
        return None
    return sha256(content.encode()).hexdigest()


# ---------------------------------------------------------------------------
# Items CRUD
# ---------------------------------------------------------------------------

def create_item(conn, *, source, source_id=None, source_url=None, title,
                author=None, content=None, content_type, file_path=None,
                duration=None, metadata=None):
    """Insert a new item. Returns the item dict including generated id."""
    item_id = str(uuid.uuid4())
    meta_json = json.dumps(metadata) if metadata else None
    conn.execute(
        """INSERT INTO items
           (id, source, source_id, source_url, title, author, content,
            content_type, content_hash, file_path, duration, metadata)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (item_id, source, source_id, source_url, title, author, content,
         content_type, _content_hash(content), file_path, duration, meta_json),
    )
    conn.commit()
    return get_item(conn, item_id)


def get_item(conn, item_id):
    """Fetch a single item by id. Returns dict or None."""
    row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    return _row_to_dict(row)


def get_item_by_source(conn, source, source_id):
    """Fetch an item by its source-specific identity. Returns dict or None."""
    row = conn.execute(
        "SELECT * FROM items WHERE source = ? AND source_id = ?",
        (source, source_id),
    ).fetchone()
    return _row_to_dict(row)


def item_exists(conn, source, source_id):
    """Check whether an item with this source + source_id already exists."""
    row = conn.execute(
        "SELECT 1 FROM items WHERE source = ? AND source_id = ?",
        (source, source_id),
    ).fetchone()
    return row is not None


def update_item(conn, item_id, **kwargs):
    """Update fields on an existing item. Returns updated item dict."""
    allowed = {
        "title", "author", "content", "content_type", "file_path",
        "duration", "metadata", "source_url",
    }
    fields = {k: v for k, v in kwargs.items() if k in allowed}
    if not fields:
        return get_item(conn, item_id)

    if "content" in fields:
        fields["content_hash"] = _content_hash(fields["content"])
    if "metadata" in fields and not isinstance(fields["metadata"], str):
        fields["metadata"] = json.dumps(fields["metadata"])

    sets = ", ".join(f"{k} = ?" for k in fields)
    vals = list(fields.values())
    conn.execute(
        f"UPDATE items SET {sets}, updated_at = datetime('now') WHERE id = ?",
        vals + [item_id],
    )
    conn.commit()
    return get_item(conn, item_id)


def delete_item(conn, item_id):
    """Remove an item and its associated edges and activity log entries."""
    conn.execute("DELETE FROM edges WHERE source_id = ? OR target_id = ?",
                 (item_id, item_id))
    conn.execute("DELETE FROM activity_log WHERE item_id = ?", (item_id,))
    conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
    conn.commit()


def list_items(conn, *, source=None, content_type=None, limit=50, offset=0):
    """List items with optional filters, newest first."""
    clauses, params = [], []
    if source:
        clauses.append("source = ?")
        params.append(source)
    if content_type:
        clauses.append("content_type = ?")
        params.append(content_type)

    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    rows = conn.execute(
        f"SELECT * FROM items {where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
        params + [limit, offset],
    ).fetchall()
    return [_row_to_dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Edges CRUD
# ---------------------------------------------------------------------------

def create_edge(conn, *, source_id, target_id, relation_type,
                weight=1.0, created_by="system", reason=None, metadata=None):
    """Create an edge between two items. Returns edge id."""
    if relation_type not in VALID_RELATION_TYPES:
        raise ValueError(
            f"Invalid relation_type {relation_type!r}. "
            f"Must be one of: {', '.join(sorted(VALID_RELATION_TYPES))}"
        )
    meta_json = json.dumps(metadata) if metadata else None
    cur = conn.execute(
        """INSERT INTO edges
           (source_id, target_id, relation_type, weight, created_by, reason, metadata)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (source_id, target_id, relation_type, weight, created_by, reason, meta_json),
    )
    conn.commit()
    return cur.lastrowid


def get_edges(conn, item_id):
    """Get all edges where item_id is source or target."""
    rows = conn.execute(
        "SELECT * FROM edges WHERE source_id = ? OR target_id = ?",
        (item_id, item_id),
    ).fetchall()
    return [_row_to_dict(r) for r in rows]


def get_edge(conn, edge_id):
    """Fetch a single edge by id."""
    row = conn.execute("SELECT * FROM edges WHERE id = ?", (edge_id,)).fetchone()
    return _row_to_dict(row)


def delete_edge(conn, edge_id):
    """Remove an edge."""
    conn.execute("DELETE FROM edges WHERE id = ?", (edge_id,))
    conn.commit()


# ---------------------------------------------------------------------------
# Activity log
# ---------------------------------------------------------------------------

def log_activity(conn, *, item_id=None, edge_id=None, actor="system",
                 action, details=None):
    """Record an activity in the provenance log."""
    if action not in VALID_ACTIONS:
        raise ValueError(
            f"Invalid action {action!r}. "
            f"Must be one of: {', '.join(sorted(VALID_ACTIONS))}"
        )
    details_json = json.dumps(details) if details else None
    conn.execute(
        """INSERT INTO activity_log (item_id, edge_id, actor, action, details)
           VALUES (?, ?, ?, ?, ?)""",
        (item_id, edge_id, actor, action, details_json),
    )
    conn.commit()


def get_activity(conn, *, item_id=None, action=None, limit=50):
    """Query the activity log with optional filters."""
    clauses, params = [], []
    if item_id:
        clauses.append("item_id = ?")
        params.append(item_id)
    if action:
        clauses.append("action = ?")
        params.append(action)

    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    rows = conn.execute(
        f"SELECT * FROM activity_log {where} ORDER BY created_at DESC LIMIT ?",
        params + [limit],
    ).fetchall()
    return [_row_to_dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Full-text search
# ---------------------------------------------------------------------------

def search_fts(conn, query, *, limit=20):
    """Search items using FTS5. Returns items ranked by relevance."""
    rows = conn.execute(
        """SELECT items.*, rank
           FROM items_fts
           JOIN items ON items.rowid = items_fts.rowid
           WHERE items_fts MATCH ?
           ORDER BY rank
           LIMIT ?""",
        (query, limit),
    ).fetchall()
    return [_row_to_dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Embeddings (require sqlite-vec)
# ---------------------------------------------------------------------------

def store_embedding(conn, item_id, embedding):
    """Store a vector embedding for an item.

    Args:
        item_id: The item UUID.
        embedding: A list/array of floats with length == EMBEDDING_DIMS.

    Raises:
        RuntimeError: If sqlite-vec is not loaded.
    """
    if not has_vec_support(conn):
        raise RuntimeError("sqlite-vec extension not available")
    import struct
    blob = struct.pack(f"{len(embedding)}f", *embedding)
    conn.execute(
        "INSERT OR REPLACE INTO item_embeddings (id, embedding) VALUES (?, ?)",
        (item_id, blob),
    )
    conn.commit()


def find_similar(conn, embedding, *, k=10, threshold=0.0):
    """Find items most similar to the given embedding vector.

    Returns list of dicts with keys: id, distance, and full item fields.
    Results are ordered by ascending distance (most similar first).
    """
    if not has_vec_support(conn):
        raise RuntimeError("sqlite-vec extension not available")
    import struct
    blob = struct.pack(f"{len(embedding)}f", *embedding)
    rows = conn.execute(
        """SELECT e.id, e.distance, items.*
           FROM item_embeddings e
           JOIN items ON items.id = e.id
           WHERE e.embedding MATCH ? AND k = ?""",
        (blob, k),
    ).fetchall()
    results = []
    for r in rows:
        d = _row_to_dict(r)
        if d.get("distance", 1.0) <= (1.0 - threshold):
            results.append(d)
    return results
