"""Reddit content source plugin.

Uses the public Reddit JSON API (no authentication required).
Fetches posts and comment trees from reddit.com URLs.
"""

import json
import re
import urllib.request
import urllib.error
from html import unescape

from ctt.sources.base import ContentMetadata, ContentSource

_REDDIT_PATTERNS = [
    r"(?:https?://)?(?:www\.)?reddit\.com/",
    r"(?:https?://)?(?:old\.)?reddit\.com/",
    r"(?:https?://)?(?:np\.)?reddit\.com/",
]

_USER_AGENT = "CTT/0.1.0 (Content-To-Text knowledge tool)"


def _fetch_json(url):
    """Fetch JSON from a URL with appropriate headers."""
    # Ensure .json suffix for Reddit API
    clean = url.split("?")[0].rstrip("/")
    if not clean.endswith(".json"):
        clean += ".json"
    query = url.split("?")[1] if "?" in url else ""
    full_url = f"{clean}?{query}" if query else clean

    req = urllib.request.Request(full_url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def _clean_text(text):
    """Clean Reddit markdown/HTML text."""
    if not text:
        return ""
    text = unescape(text)
    # Strip common Reddit formatting artifacts
    text = re.sub(r"&amp;#x200B;|&#x200B;|\u200b", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _extract_comments(comment_data, depth=0, max_depth=6):
    """Recursively extract comments into readable text."""
    lines = []
    if not isinstance(comment_data, dict):
        return lines

    children = comment_data.get("data", {}).get("children", [])
    for child in children:
        if child.get("kind") != "t1":
            continue
        data = child.get("data", {})
        author = data.get("author", "[deleted]")
        body = _clean_text(data.get("body", ""))
        score = data.get("score", 0)

        if not body or body == "[deleted]" or body == "[removed]":
            continue

        indent = "  " * depth
        lines.append(f"{indent}**u/{author}** ({score} pts):\n{indent}{body}")

        # Recurse into replies
        replies = data.get("replies")
        if replies and isinstance(replies, dict) and depth < max_depth:
            lines.extend(_extract_comments(replies, depth + 1, max_depth))

    return lines


class RedditSource(ContentSource):
    """Reddit post/thread source using the public JSON API."""

    name = "reddit"

    def detect(self, url: str) -> bool:
        return any(re.match(pat, url) for pat in _REDDIT_PATTERNS)

    def get_metadata(self, url: str) -> ContentMetadata:
        data = _fetch_json(url)
        # Reddit returns a list: [post_listing, comments_listing]
        post = data[0]["data"]["children"][0]["data"]
        subreddit = post.get("subreddit", "unknown")
        return ContentMetadata(
            source="reddit",
            source_id=post.get("id", ""),
            source_url=url,
            title=post.get("title", "Untitled"),
            author=f"r/{subreddit}",
            content_type="thread",
            metadata={
                "subreddit": subreddit,
                "author": post.get("author", "[deleted]"),
                "score": post.get("score", 0),
                "num_comments": post.get("num_comments", 0),
            },
        )

    def fetch_content(self, url: str, work_dir: str) -> str | None:
        """Fetch post body + comment tree as formatted text."""
        try:
            data = _fetch_json(url)
        except Exception:
            return None

        post = data[0]["data"]["children"][0]["data"]
        title = post.get("title", "Untitled")
        selftext = _clean_text(post.get("selftext", ""))
        author = post.get("author", "[deleted]")
        subreddit = post.get("subreddit", "unknown")
        score = post.get("score", 0)

        parts = [
            f"**{title}**",
            f"Posted by u/{author} in r/{subreddit} ({score} pts)",
        ]
        if selftext:
            parts.append(f"\n{selftext}")

        # Extract comments
        if len(data) > 1:
            comments = _extract_comments(data[1])
            if comments:
                parts.append("\n---\n\n## Comments\n")
                parts.extend(comments)

        return "\n\n".join(parts)

    def list_collection(self, url: str) -> list[ContentMetadata] | None:
        """List posts from a subreddit listing."""
        # Only handle subreddit URLs (not individual posts)
        if re.search(r"/comments/", url):
            return None

        try:
            data = _fetch_json(url)
        except (urllib.error.URLError, json.JSONDecodeError):
            return None

        if not isinstance(data, dict):
            return None

        posts = data.get("data", {}).get("children", [])
        if not posts:
            return None

        result = []
        for child in posts:
            if child.get("kind") != "t3":
                continue
            post = child.get("data", {})
            post_id = post.get("id", "")
            subreddit = post.get("subreddit", "unknown")
            result.append(ContentMetadata(
                source="reddit",
                source_id=post_id,
                source_url=f"https://www.reddit.com{post.get('permalink', '')}",
                title=post.get("title", "Untitled"),
                author=f"r/{subreddit}",
                content_type="thread",
                metadata={
                    "subreddit": subreddit,
                    "score": post.get("score", 0),
                    "num_comments": post.get("num_comments", 0),
                },
            ))
        return result if result else None

    def search(self, query: str, max_results: int = 10) -> list[ContentMetadata]:
        url = f"https://www.reddit.com/search.json?q={urllib.parse.quote(query)}&limit={max_results}"
        try:
            data = _fetch_json(url)
        except Exception:
            return []

        results = []
        for child in data.get("data", {}).get("children", []):
            post = child.get("data", {})
            post_id = post.get("id", "")
            subreddit = post.get("subreddit", "unknown")
            results.append(ContentMetadata(
                source="reddit",
                source_id=post_id,
                source_url=f"https://www.reddit.com{post.get('permalink', '')}",
                title=post.get("title", "Untitled"),
                author=f"r/{subreddit}",
                content_type="thread",
            ))
        return results
