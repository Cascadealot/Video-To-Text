"""Content source plugins for CTT.

Source detection order matters: specific sources checked first, article is fallback.
"""

from ctt.sources.youtube import YouTubeSource
from ctt.sources.reddit import RedditSource
from ctt.sources.podcast import PodcastSource
from ctt.sources.article import ArticleSource

# Ordered: most specific first, article (catch-all) last
SOURCE_CLASSES = [YouTubeSource, RedditSource, PodcastSource, ArticleSource]


def detect_source(url):
    """Return the first source that matches the URL, or None."""
    for cls in SOURCE_CLASSES:
        source = cls()
        if source.detect(url):
            return source
    return None


def get_source_names():
    """Return list of registered source names."""
    return [cls.name for cls in SOURCE_CLASSES if hasattr(cls, "name")]
