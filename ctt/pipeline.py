"""CTT ingest pipeline.

Orchestrates: source detection → metadata → dedup → fetch → store → embed → connect → log.
"""

import tempfile
from datetime import datetime
from pathlib import Path

import click

from ctt import db
from ctt.sources import SOURCE_CLASSES, detect_source
from ctt.sources.base import ContentMetadata
from ctt.sources.youtube import YouTubeSource
from ctt.sources.podcast import PodcastSource
from ctt.config import get_config, add_to_history
from ctt.naming import generate_filename
from ctt.transcriber import build_markdown


class Pipeline:
    """Content ingestion pipeline."""

    def __init__(self, conn=None):
        self.conn = conn or db.get_db()

    def _make_sources(self, model=None, cookies_from_browser=None):
        """Instantiate all sources with runtime config."""
        cfg = get_config()
        model = model or cfg["model"]
        cookies = cookies_from_browser or cfg.get("cookies_from_browser") or None

        sources = []
        for cls in SOURCE_CLASSES:
            if cls is YouTubeSource:
                sources.append(cls(model=model, cookies_from_browser=cookies))
            elif cls is PodcastSource:
                sources.append(cls(model=model))
            else:
                sources.append(cls())
        return sources

    def detect_source(self, url, **kwargs):
        """Find the source plugin that handles this URL."""
        for source in self._make_sources(**kwargs):
            if source.detect(url):
                return source
        return None

    def ingest(self, url, *, model=None, output_dir=None, prefix=None,
               cookies_from_browser=None, skip_duplicate=True):
        """Full ingest pipeline. Returns item dict or None on failure."""
        cfg = get_config()
        model = model or cfg["model"]
        output_dir = output_dir or cfg["output_dir"]
        prefix = prefix or cfg["prefix"]
        cookies = cookies_from_browser or cfg.get("cookies_from_browser") or None

        # 1. Detect source
        source = self.detect_source(url, model=model, cookies_from_browser=cookies)
        if source is None:
            click.echo(f"  No source handler for URL: {url}")
            return None

        # 2. Get metadata
        click.echo(f"  Fetching metadata [{source.name}]...")
        metadata = source.get_metadata(url)

        # 3. Check duplicate in DB
        if skip_duplicate and db.item_exists(self.conn, metadata.source, metadata.source_id):
            click.echo(f"  Skipping (already in database): {metadata.title}")
            return db.get_item_by_source(self.conn, metadata.source, metadata.source_id)

        click.echo(f"  Title: {metadata.title}")
        click.echo(f"  Source: {metadata.author}")
        if metadata.duration:
            click.echo(f"  Duration: {metadata.duration}")

        # 4. Fetch content
        with tempfile.TemporaryDirectory() as work_dir:
            content = source.fetch_content(url, work_dir)

        if content is None:
            click.echo("  Failed to fetch content. Skipping.")
            return None

        # 5. Build and save markdown
        date = datetime.now().strftime("%Y-%m-%d")
        markdown = build_markdown(
            metadata.title, url, metadata.author, date,
            metadata.duration or "", content,
        )
        filename = generate_filename(metadata.title, prefix)
        out_path = Path(output_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        full_path = out_path / filename
        full_path.write_text(markdown)
        click.echo(f"  Saved: {full_path}")

        # 6. Store in knowledge DB
        item = db.create_item(
            self.conn,
            source=metadata.source,
            source_id=metadata.source_id,
            source_url=metadata.source_url,
            title=metadata.title,
            author=metadata.author,
            content=content,
            content_type=metadata.content_type,
            file_path=str(full_path),
            duration=metadata.duration,
            metadata=metadata.metadata,
        )

        # 7. Record in VTT history for backward compatibility
        if metadata.source_id:
            add_to_history(metadata.source_id)

        # 8. Generate embedding + auto-similarity edges
        self._embed_and_connect(item)

        # 9. Log provenance
        db.log_activity(
            self.conn, item_id=item["id"], actor="system", action="ingested",
            details={"source_url": url, "source_type": source.name},
        )

        return item

    def _embed_and_connect(self, item):
        """Generate embedding and create similarity edges. Best-effort."""
        try:
            from ctt.embedding import embed_item_text
            embedding = embed_item_text(item["title"], item.get("content"))
            db.store_embedding(self.conn, item["id"], embedding)

            # Find similar existing items (cross-source!)
            similar = db.find_similar(self.conn, embedding, k=5)
            for match in similar:
                if match["id"] != item["id"]:
                    distance = match.get("distance", 1.0)
                    weight = max(0.0, 1.0 - distance)
                    if weight >= 0.5:
                        db.create_edge(
                            self.conn,
                            source_id=item["id"],
                            target_id=match["id"],
                            relation_type="similar",
                            weight=round(weight, 3),
                            created_by="auto",
                            reason="Cosine similarity on ingest",
                        )
        except Exception as e:
            click.echo(f"  Warning: embedding/similarity skipped: {e}")


def record_ingestion(*, source, source_id, source_url, title, author,
                     content, content_type, file_path=None, duration=None,
                     metadata=None, conn=None):
    """Record an already-transcribed item in the knowledge DB.

    Called by the VTT compatibility layer after transcribe_video succeeds.
    This is best-effort: failures are silently ignored.
    """
    own_conn = conn is None
    if own_conn:
        conn = db.get_db()
    try:
        if db.item_exists(conn, source, source_id):
            return db.get_item_by_source(conn, source, source_id)

        item = db.create_item(
            conn,
            source=source,
            source_id=source_id,
            source_url=source_url,
            title=title,
            author=author,
            content=content,
            content_type=content_type,
            file_path=file_path,
            duration=duration,
            metadata=metadata,
        )

        # Embedding + similarity (best-effort)
        try:
            from ctt.embedding import embed_item_text
            embedding = embed_item_text(title, content)
            db.store_embedding(conn, item["id"], embedding)

            similar = db.find_similar(conn, embedding, k=5)
            for match in similar:
                if match["id"] != item["id"]:
                    distance = match.get("distance", 1.0)
                    weight = max(0.0, 1.0 - distance)
                    if weight >= 0.5:
                        db.create_edge(
                            conn,
                            source_id=item["id"],
                            target_id=match["id"],
                            relation_type="similar",
                            weight=round(weight, 3),
                            created_by="auto",
                            reason="Cosine similarity on ingest",
                        )
        except Exception:
            pass

        db.log_activity(
            conn, item_id=item["id"], actor="system", action="ingested",
            details={"source_url": source_url},
        )
        return item
    finally:
        if own_conn:
            conn.close()
