"""Strict path-traversal protection for vault/redgifs/<creator>/ files."""
from __future__ import annotations

from pathlib import Path

from ...services.redgifs_media import redgifs_root

VIDEO_SUFFIXES = {".mp4", ".webm", ".mkv", ".mov", ".m4v"}


def safe_segment(name: str, *, kind: str = "name") -> str:
    text = (name or "").strip()
    if not text or text in {".", ".."}:
        raise ValueError(f"invalid {kind}")
    if "/" in text or "\\" in text or "\x00" in text:
        raise ValueError(f"invalid {kind}")
    if ".." in text:
        raise ValueError(f"invalid {kind}")
    return text


def resolve_under_root(*parts: str) -> Path:
    root = redgifs_root().resolve()
    dest = root.joinpath(*parts).resolve()
    if dest != root and root not in dest.parents:
        raise ValueError("path escapes vault")
    return dest


def resolve_creator_dir(creator: str) -> Path:
    folder = safe_segment(creator, kind="creator")
    dest = resolve_under_root(folder)
    if not dest.is_dir():
        raise FileNotFoundError("creator not found")
    return dest


def resolve_video(creator: str, filename: str) -> Path:
    folder = resolve_creator_dir(creator)
    name = safe_segment(filename, kind="file")
    dest = resolve_under_root(folder.name, name)
    if not dest.is_file():
        raise FileNotFoundError("file not found")
    if dest.suffix.lower() not in VIDEO_SUFFIXES:
        raise FileNotFoundError("file not found")
    return dest


def info_sidecar(video: Path) -> Path:
    candidate = video.parent / f"{video.stem}.info.json"
    if candidate.is_file():
        return candidate
    alt = video.with_suffix(".info.json")
    return alt if alt.is_file() else candidate
