"""VTT CLI -- Click-based command-line interface."""

import click

from vtt.config import get_config, set_config
from vtt.playlist import is_playlist_url, transcribe_playlist
from vtt.scheduler import (
    generate_cron_entry,
    run_scheduled_searches,
    schedule_add,
    schedule_list,
    schedule_remove,
)
from vtt.transcriber import transcribe_video


@click.group()
@click.version_option(package_name="vtt")
def cli():
    """VTT (Video-To-Text) -- YouTube video transcription tool."""


# --- transcribe ---

@cli.command()
@click.argument("url")
@click.option("--model", type=click.Choice(["tiny", "base", "small", "medium", "large"]),
              default=None, help="Whisper model to use (default: from config)")
@click.option("--output", "output_dir", default=None,
              help="Output directory (default: from config)")
@click.option("--prefix", default=None,
              help="Filename prefix (default: from config)")
@click.option("--cookies-from-browser", default=None,
              help="Browser to extract cookies from (e.g., chrome, firefox)")
def transcribe(url, model, output_dir, prefix, cookies_from_browser):
    """Transcribe a YouTube video or playlist."""
    if is_playlist_url(url):
        transcribe_playlist(
            url,
            model=model,
            output_dir=output_dir,
            prefix=prefix,
            cookies_from_browser=cookies_from_browser,
        )
    else:
        result = transcribe_video(
            url,
            model=model,
            output_dir=output_dir,
            prefix=prefix,
            cookies_from_browser=cookies_from_browser,
        )
        if result:
            click.echo(f"\nDone! Output: {result}")
        else:
            click.echo("\nNo output produced.")


# --- schedule ---

@cli.group()
def schedule():
    """Manage scheduled searches for automatic transcription."""


@schedule.command("add")
@click.option("--query", default=None, help="Search query (topic)")
@click.option("--channel", default=None, help="YouTube channel (e.g., @channelname)")
@click.option("--playlist", "playlist_url", default=None, help="Playlist URL")
def schedule_add_cmd(query, channel, playlist_url):
    """Add a new scheduled search."""
    if query:
        schedule_add("query", query)
    elif channel:
        schedule_add("channel", channel)
    elif playlist_url:
        schedule_add("playlist", playlist_url)
    else:
        click.echo("Provide one of: --query, --channel, or --playlist")


@schedule.command("list")
def schedule_list_cmd():
    """List all scheduled searches."""
    schedule_list()


@schedule.command("remove")
@click.argument("search_id", type=int)
def schedule_remove_cmd(search_id):
    """Remove a scheduled search by ID."""
    schedule_remove(search_id)


@schedule.command("run")
@click.option("--model", default=None, help="Whisper model to use")
@click.option("--output", "output_dir", default=None, help="Output directory")
@click.option("--prefix", default=None, help="Filename prefix")
@click.option("--cookies-from-browser", default=None, help="Browser for cookies")
def schedule_run_cmd(model, output_dir, prefix, cookies_from_browser):
    """Run all scheduled searches now."""
    run_scheduled_searches(
        model=model,
        output_dir=output_dir,
        prefix=prefix,
        cookies_from_browser=cookies_from_browser,
    )


@schedule.command("cron")
@click.option("--interval", default=6, type=int, help="Hours between runs (default: 6)")
def schedule_cron_cmd(interval):
    """Generate a crontab entry for scheduled runs."""
    entry = generate_cron_entry(interval)
    click.echo("Add this to your crontab (crontab -e):")
    click.echo(f"  {entry}")


# --- config ---

@cli.group()
def config():
    """Manage VTT configuration."""


@config.command("set")
@click.argument("key")
@click.argument("value")
def config_set_cmd(key, value):
    """Set a configuration value."""
    valid_keys = ("output_dir", "prefix", "model", "start_number")
    if key not in valid_keys:
        click.echo(f"Unknown key '{key}'. Valid: {', '.join(valid_keys)}")
        return
    set_config(key, value)
    click.echo(f"Set {key} = {value}")


@config.command("show")
def config_show_cmd():
    """Show current configuration."""
    cfg = get_config()
    click.echo("VTT Configuration:")
    for key, value in sorted(cfg.items()):
        click.echo(f"  {key}: {value}")


if __name__ == "__main__":
    cli()
