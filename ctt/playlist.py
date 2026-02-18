"""Playlist transcription -- Module B.

Enumerate playlist videos and transcribe each sequentially.
NEVER run multiple Whisper processes in parallel on CPU.
"""

import subprocess

import click

from ctt.transcriber import transcribe_video


def get_playlist_urls(playlist_url: str) -> list[dict]:
    """Get all video URLs and titles from a playlist."""
    result = subprocess.run(
        [
            "yt-dlp",
            "--flat-playlist",
            "--print", "%(url)s\t%(title)s",
            playlist_url,
        ],
        capture_output=True, text=True, timeout=120,
    )
    if result.returncode != 0:
        click.echo(f"Failed to enumerate playlist: {result.stderr.strip()}")
        return []

    entries = []
    for line in result.stdout.strip().splitlines():
        parts = line.split("\t", 1)
        if len(parts) == 2:
            entries.append({"url": parts[0], "title": parts[1]})
        elif parts[0]:
            entries.append({"url": parts[0], "title": "Unknown"})
    return entries


def is_playlist_url(url: str) -> bool:
    """Check if a URL is a YouTube playlist."""
    return "playlist?list=" in url or "&list=" in url


def transcribe_playlist(
    playlist_url: str,
    model: str | None = None,
    output_dir: str | None = None,
    prefix: str | None = None,
    cookies_from_browser: str | None = None,
) -> list[str]:
    """Transcribe all videos in a playlist sequentially. Returns list of output paths."""
    click.echo("Enumerating playlist...")
    entries = get_playlist_urls(playlist_url)
    if not entries:
        click.echo("No videos found in playlist.")
        return []

    total = len(entries)
    click.echo(f"Found {total} videos in playlist.")

    results = []
    for i, entry in enumerate(entries, 1):
        url = entry["url"]
        title = entry["title"]
        click.echo(f"\nTranscribing {i}/{total}: {title}")

        # Ensure full YouTube URL
        if not url.startswith("http"):
            url = f"https://www.youtube.com/watch?v={url}"

        path = transcribe_video(
            url,
            model=model,
            output_dir=output_dir,
            prefix=prefix,
            cookies_from_browser=cookies_from_browser,
        )
        if path:
            results.append(path)

    click.echo(f"\nPlaylist complete: {len(results)}/{total} videos transcribed.")
    return results
