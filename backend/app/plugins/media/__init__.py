"""UBETRA media plugin.

The library is part of the app. Instructor and the media browser both read it.
Scraping is RedGIFs only for now. AI collections can be added later on top of
the same tag list.
"""

from .library import list_tags, videos_for_tags

__all__ = ["list_tags", "videos_for_tags"]
