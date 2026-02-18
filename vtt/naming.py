"""File naming and title sanitization for VTT output files.

Format: {PREFIX}-{NUMBER}-{Sanitized-Title}.md
Example: VTT-10-The-OpenClaw-Saga.md
"""

import re

from vtt.config import get_config, increment_counter


def sanitize_title(title: str, max_length: int = 60) -> str:
    """Sanitize a video title for use in a filename.

    - Replace spaces with hyphens
    - Remove special characters (keep alphanumeric and hyphens)
    - Collapse multiple hyphens
    - Truncate to max_length
    """
    sanitized = title.replace(" ", "-")
    sanitized = re.sub(r"[^a-zA-Z0-9\-]", "", sanitized)
    sanitized = re.sub(r"-{2,}", "-", sanitized)
    sanitized = sanitized.strip("-")
    if len(sanitized) > max_length:
        sanitized = sanitized[:max_length].rstrip("-")
    return sanitized


def generate_filename(title: str, prefix: str | None = None) -> str:
    """Generate the next output filename, consuming a tracking number."""
    if prefix is None:
        prefix = get_config()["prefix"]
    number = increment_counter()
    safe_title = sanitize_title(title)
    return f"{prefix}-{number}-{safe_title}.md"
