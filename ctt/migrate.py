"""Migration utility: VTT (~/.vtt/) -> CTT (~/.ctt/).

Migrates:
  - config.json (copies settings, updates prefix VTT -> CTT)
  - state.json (copies counter)
  - history.json (imports video IDs into knowledge.db as items)
  - searches.json (copies as-is)
"""

import json
import shutil
from pathlib import Path

import click


VTT_DIR = Path.home() / ".vtt"


def migrate_vtt_to_ctt():
    """Run the full VTT -> CTT migration."""
    if not VTT_DIR.exists():
        click.echo("No ~/.vtt directory found. Nothing to migrate.")
        return

    from ctt.config import CTT_DIR, _write_json, _read_json

    click.echo(f"Migrating VTT data from {VTT_DIR} to {CTT_DIR}...")
    CTT_DIR.mkdir(parents=True, exist_ok=True)

    migrated = []

    # 1. Config
    vtt_config = VTT_DIR / "config.json"
    ctt_config = CTT_DIR / "config.json"
    if vtt_config.exists() and not ctt_config.exists():
        cfg = json.loads(vtt_config.read_text())
        # Update prefix if it's still the VTT default
        if cfg.get("prefix") == "VTT":
            cfg["prefix"] = "CTT"
        _write_json(ctt_config, cfg)
        migrated.append("config.json")

    # 2. State (counter)
    vtt_state = VTT_DIR / "state.json"
    ctt_state = CTT_DIR / "state.json"
    if vtt_state.exists() and not ctt_state.exists():
        shutil.copy2(vtt_state, ctt_state)
        migrated.append("state.json")

    # 3. Searches
    vtt_searches = VTT_DIR / "searches.json"
    ctt_searches = CTT_DIR / "searches.json"
    if vtt_searches.exists() and not ctt_searches.exists():
        shutil.copy2(vtt_searches, ctt_searches)
        migrated.append("searches.json")

    # 4. History -> knowledge.db
    vtt_history = VTT_DIR / "history.json"
    if vtt_history.exists():
        history_ids = json.loads(vtt_history.read_text())
        if history_ids:
            count = _migrate_history_to_db(history_ids)
            migrated.append(f"history.json ({count} items)")

    # 5. Also copy history.json as-is for backward compat
    ctt_history = CTT_DIR / "history.json"
    if vtt_history.exists() and not ctt_history.exists():
        shutil.copy2(vtt_history, ctt_history)

    if migrated:
        click.echo(f"Migrated: {', '.join(migrated)}")
    else:
        click.echo("Nothing new to migrate (CTT files already exist).")

    click.echo("Migration complete.")


def _migrate_history_to_db(video_ids):
    """Import VTT history video IDs as items in the knowledge database."""
    from ctt import db

    conn = db.get_db()
    count = 0

    for vid_id in video_ids:
        if db.item_exists(conn, "youtube", vid_id):
            continue

        db.create_item(
            conn,
            source="youtube",
            source_id=vid_id,
            source_url=f"https://www.youtube.com/watch?v={vid_id}",
            title=f"YouTube video {vid_id}",
            content_type="transcript",
            metadata={"migrated_from": "vtt_history"},
        )
        count += 1

    conn.close()
    click.echo(f"  Imported {count} video IDs into knowledge database.")
    return count
