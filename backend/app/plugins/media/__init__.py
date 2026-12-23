"""UBETRA media plugin.

The library is part of the app. Instructor and the media browser both read
`.info.json` tags from vault/redgifs/<creator>/.
"""

from .library import iter_videos, list_creators, list_tags, search_videos, videos_for_tags

__all__ = [
    "iter_videos",
    "list_creators",
    "list_tags",
    "search_videos",
    "videos_for_tags",
]
