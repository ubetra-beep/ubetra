"""Path-safe vault/redgifs/<creator>/ layout."""
from __future__ import annotations

import re
from pathlib import Path

SAFE_NAME = re.compile(r"^[A-Za-z0-9._-]+$")
VIDEO_SUFFIXES = {".mp4", ".webm", ".mkv", ".mov", ".m4v"}


def redgifs_root(raw: str | None = None) -> Path:
    text = (raw or "").strip() or "/vault/redgifs"
    return Path(text).expanduser()


def safe_segment(name: str, *, kind: str = "name") -> str:
    text = (name or "").strip()
    if not text or text in {".", ".."}:
        raise ValueError(f"invalid {kind}")
    if "/" in text or "\\" in text or "\x00" in text:
        raise ValueError(f"invalid {kind}")
    if text.startswith(".") and text not in {".info.json"}:
        # Allow normal creator handles; reject hidden traversal tricks.
        if ".." in text:
            raise ValueError(f"invalid {kind}")
    cleaned = text.replace("｜", "_").replace("|", "_")
    if not cleaned or cleaned in {".", ".."}:
        raise ValueError(f"invalid {kind}")
    return cleaned


def resolve_under(root: Path, *parts: str) -> Path:
    base = root.resolve()
    dest = base.joinpath(*parts).resolve()
    if dest != base and base not in dest.parents:
        raise ValueError("path escapes vault")
    return dest


def creator_dir(root: Path, creator: str, *, create: bool = False) -> Path:
    folder = safe_segment(creator, kind="creator")
    dest = resolve_under(root, folder)
    if create:
        dest.mkdir(parents=True, exist_ok=True)
    return dest


def media_file(root: Path, creator: str, filename: str) -> Path:
    folder = creator_dir(root, creator)
    name = safe_segment(filename, kind="file")
    dest = resolve_under(root, folder.name, name)
    if dest.suffix.lower() not in VIDEO_SUFFIXES and not dest.name.endswith(".info.json"):
        raise ValueError("invalid file")
    return dest
