"""Core transcription logic: download audio and transcribe with Whisper.

Module A -- Single video transcription.
"""

import shutil
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path

import click
import whisper

from vtt.config import add_to_history, get_config, is_already_transcribed
from vtt.naming import generate_filename

VALID_MODELS = ("tiny", "base", "small", "medium", "large")
MAX_RETRIES = 3


def extract_video_id(url: str) -> str | None:
    """Extract the YouTube video ID from a URL."""
    try:
        result = subprocess.run(
            ["yt-dlp", "--print", "id", "--no-download", url],
            capture_output=True, text=True, timeout=120,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except subprocess.TimeoutExpired:
        click.echo("  Warning: timed out fetching video ID")
    return None


def get_video_metadata(url: str) -> dict:
    """Fetch video metadata via yt-dlp in a single call."""
    sep = "|||"
    template = f"%(title)s{sep}%(channel)s{sep}%(duration_string)s{sep}%(id)s"
    try:
        result = subprocess.run(
            ["yt-dlp", "--print", template, "--no-download", url],
            capture_output=True, text=True, timeout=120,
        )
    except subprocess.TimeoutExpired:
        click.echo("  Warning: timed out fetching metadata")
        return {"title": "Untitled", "channel": "Unknown", "duration_string": "Unknown", "id": "Unknown"}

    if result.returncode != 0:
        return {"title": "Untitled", "channel": "Unknown", "duration_string": "Unknown", "id": "Unknown"}

    parts = result.stdout.strip().split(sep)
    keys = ["title", "channel", "duration_string", "id"]
    meta = {}
    for i, key in enumerate(keys):
        meta[key] = parts[i] if i < len(parts) else "Unknown"
    return meta


def download_audio(url: str, output_path: str, cookies_from_browser: str | None = None) -> bool:
    """Download audio from a YouTube URL as WAV with retry logic."""
    cmd = [
        "yt-dlp",
        "-x", "--audio-format", "wav",
        "--remote-components", "ejs:github",
        "-o", output_path,
        url,
    ]
    if cookies_from_browser:
        cmd.extend(["--cookies-from-browser", cookies_from_browser])

    for attempt in range(1, MAX_RETRIES + 1):
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if result.returncode == 0:
            return True
        if attempt < MAX_RETRIES:
            wait = 2 ** attempt
            click.echo(f"  Download failed (attempt {attempt}/{MAX_RETRIES}), retrying in {wait}s...")
            time.sleep(wait)
        else:
            click.echo(f"  Download failed after {MAX_RETRIES} attempts: {result.stderr.strip()}")
            if "Sign in" in result.stderr or "login" in result.stderr.lower():
                click.echo("  Hint: try --cookies-from-browser chrome")
    return False


def transcribe_audio(audio_path: str, model_name: str = "small") -> dict | None:
    """Transcribe an audio file with Whisper. Returns the result dict."""
    if model_name not in VALID_MODELS:
        click.echo(f"  Invalid model '{model_name}'. Valid: {', '.join(VALID_MODELS)}")
        return None
    click.echo(f"  Loading Whisper model '{model_name}'...")
    model = whisper.load_model(model_name)
    click.echo(f"  Transcribing (this may take a while)...")
    result = model.transcribe(audio_path)
    return result


def format_transcript(segments: list, gap_threshold: float = 2.0) -> str:
    """Format Whisper segments into clean paragraph text.

    Insert paragraph breaks where gaps between segments exceed gap_threshold seconds.
    """
    if not segments:
        return ""

    paragraphs = []
    current_paragraph = []

    for i, seg in enumerate(segments):
        text = seg["text"].strip()
        if not text:
            continue
        current_paragraph.append(text)

        if i + 1 < len(segments):
            gap = segments[i + 1]["start"] - seg["end"]
            if gap > gap_threshold:
                paragraphs.append(" ".join(current_paragraph))
                current_paragraph = []

    if current_paragraph:
        paragraphs.append(" ".join(current_paragraph))

    return "\n\n".join(paragraphs)


def build_markdown(title: str, url: str, channel: str, date: str,
                   duration: str, transcript_text: str) -> str:
    """Build the final markdown document."""
    return (
        f"# {title}\n\n"
        f"**Source:** {url}\n"
        f"**Channel:** {channel}\n"
        f"**Transcribed:** {date}\n"
        f"**Duration:** {duration}\n\n"
        f"---\n\n"
        f"{transcript_text}\n"
    )


def check_disk_space(path: str, required_mb: int = 500) -> bool:
    """Check if there's enough disk space at the given path."""
    usage = shutil.disk_usage(path)
    free_mb = usage.free // (1024 * 1024)
    if free_mb < required_mb:
        click.echo(f"  Warning: Only {free_mb}MB free at {path} (need ~{required_mb}MB)")
        return False
    return True


def transcribe_video(
    url: str,
    model: str | None = None,
    output_dir: str | None = None,
    prefix: str | None = None,
    cookies_from_browser: str | None = None,
    skip_duplicate: bool = True,
) -> str | None:
    """Full pipeline: download, transcribe, save markdown. Returns output path or None."""
    cfg = get_config()
    model = model or cfg["model"]
    output_dir = output_dir or cfg["output_dir"]
    prefix = prefix or cfg["prefix"]

    # Fetch metadata (single yt-dlp call gets ID + all metadata)
    click.echo("  Fetching video metadata...")
    meta = get_video_metadata(url)
    video_id = meta.get("id")
    title = meta.get("title", "Untitled")
    channel = meta.get("channel", "Unknown")
    duration = meta.get("duration_string", "Unknown")

    # Check for duplicate
    if video_id and skip_duplicate and is_already_transcribed(video_id):
        click.echo(f"  Skipping (already transcribed): {video_id}")
        return None

    click.echo(f"  Title: {title}")
    click.echo(f"  Channel: {channel}")
    click.echo(f"  Duration: {duration}")

    # Check disk space
    check_disk_space(output_dir)

    # Download audio to temp file
    with tempfile.TemporaryDirectory() as tmpdir:
        audio_path = str(Path(tmpdir) / "audio.wav")
        click.echo("  Downloading audio...")
        if not download_audio(url, audio_path, cookies_from_browser):
            click.echo("  Failed to download audio. Skipping.")
            return None

        # Transcribe
        result = transcribe_audio(audio_path, model)
        if result is None:
            click.echo("  Transcription failed. Skipping.")
            return None

    # Format output
    transcript_text = format_transcript(result.get("segments", []))
    date = datetime.now().strftime("%Y-%m-%d")
    markdown = build_markdown(title, url, channel, date, duration, transcript_text)

    # Generate filename and save
    filename = generate_filename(title, prefix)
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    full_path = out_path / filename
    full_path.write_text(markdown)

    # Record in history
    if video_id:
        add_to_history(video_id)

    # Store in CTT knowledge database (best-effort)
    try:
        from ctt.pipeline import record_ingestion
        record_ingestion(
            source="youtube", source_id=video_id, source_url=url,
            title=title, author=channel, content=transcript_text,
            content_type="transcript", file_path=str(full_path),
            duration=duration,
        )
    except Exception:
        pass

    click.echo(f"  Saved: {full_path}")
    return str(full_path)
