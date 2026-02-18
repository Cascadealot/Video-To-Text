"""Scheduler / Auto-Search -- Module D.

Manage saved searches and find new videos to transcribe.
"""

import subprocess

import click

from ctt.config import add_search, get_searches, remove_search
from ctt.transcriber import transcribe_video


def search_youtube(query: str, max_results: int = 5) -> list[dict]:
    """Use yt-dlp to search YouTube and return video info."""
    result = subprocess.run(
        [
            "yt-dlp",
            f"ytsearch{max_results}:{query}",
            "--flat-playlist",
            "--print", "%(id)s\t%(title)s",
        ],
        capture_output=True, text=True, timeout=60,
    )
    if result.returncode != 0:
        return []

    entries = []
    for line in result.stdout.strip().splitlines():
        parts = line.split("\t", 1)
        if len(parts) == 2:
            entries.append({"id": parts[0], "title": parts[1]})
    return entries


def get_channel_videos(channel: str, max_results: int = 5) -> list[dict]:
    """Get recent videos from a channel."""
    url = f"https://www.youtube.com/{channel}/videos"
    result = subprocess.run(
        [
            "yt-dlp",
            "--flat-playlist",
            "--playlist-end", str(max_results),
            "--print", "%(id)s\t%(title)s",
            url,
        ],
        capture_output=True, text=True, timeout=60,
    )
    if result.returncode != 0:
        return []

    entries = []
    for line in result.stdout.strip().splitlines():
        parts = line.split("\t", 1)
        if len(parts) == 2:
            entries.append({"id": parts[0], "title": parts[1]})
    return entries


def run_scheduled_searches(
    model: str | None = None,
    output_dir: str | None = None,
    prefix: str | None = None,
    cookies_from_browser: str | None = None,
) -> int:
    """Run all scheduled searches and transcribe new videos. Returns count of transcribed."""
    searches = get_searches()
    if not searches:
        click.echo("No scheduled searches configured.")
        return 0

    total_transcribed = 0

    for search in searches:
        stype = search["type"]
        value = search["value"]
        click.echo(f"\nRunning search: [{stype}] {value}")

        if stype == "query":
            entries = search_youtube(value)
        elif stype == "channel":
            entries = get_channel_videos(value)
        elif stype == "playlist":
            from ctt.playlist import get_playlist_urls
            raw = get_playlist_urls(value)
            entries = []
            for e in raw:
                vid_id = e["url"]
                if not vid_id.startswith("http"):
                    entries.append({"id": vid_id, "title": e["title"]})
        else:
            click.echo(f"  Unknown search type: {stype}")
            continue

        if not entries:
            click.echo("  No videos found.")
            continue

        click.echo(f"  Found {len(entries)} videos.")
        for entry in entries:
            vid_id = entry["id"]
            url = f"https://www.youtube.com/watch?v={vid_id}"
            click.echo(f"  Processing: {entry['title']}")
            path = transcribe_video(
                url,
                model=model,
                output_dir=output_dir,
                prefix=prefix,
                cookies_from_browser=cookies_from_browser,
                skip_duplicate=True,
            )
            if path:
                total_transcribed += 1

    click.echo(f"\nScheduled run complete: {total_transcribed} new videos transcribed.")
    return total_transcribed


def generate_cron_entry(interval_hours: int = 6) -> str:
    """Generate a crontab entry for running scheduled searches."""
    import shutil
    ctt_path = shutil.which("ctt") or "ctt"
    return f"0 */{interval_hours} * * * {ctt_path} schedule run"


def schedule_add(search_type: str, value: str):
    entry = add_search(search_type, value)
    click.echo(f"Added search #{entry['id']}: [{search_type}] {value}")


def schedule_list():
    searches = get_searches()
    if not searches:
        click.echo("No scheduled searches.")
        return
    for s in searches:
        click.echo(f"  #{s['id']}  [{s['type']}]  {s['value']}")


def schedule_remove(search_id: int):
    if remove_search(search_id):
        click.echo(f"Removed search #{search_id}")
    else:
        click.echo(f"Search #{search_id} not found.")
