"""RedGIFs library: tags from sidecar info.json, videos counted per tag."""
from __future__ import annotations

import json
from pathlib import Path

from ...services.redgifs_media import _is_growing, redgifs_root

VIDEO_SUFFIXES = {".mp4", ".webm", ".mkv", ".mov", ".m4v"}


def _read_tags(path: Path) -> list[str]:
    info = path.parent / f"{path.stem}.info.json"
    if not info.is_file():
        return []
    try:
        data = json.loads(info.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    raw = data.get("tags") or data.get("categories") or []
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for item in raw:
        label = str(item or "").strip()
        key = label.lower()
        if not label or key in seen:
            continue
        seen.add(key)
        out.append(label)
    return out


def iter_videos() -> list[dict]:
    root = redgifs_root()
    if not root.is_dir():
        return []
    rows: list[dict] = []
    for path in root.rglob("*"):
        if not path.is_file() or path.name.startswith("."):
            continue
        if path.suffix.lower() not in VIDEO_SUFFIXES or _is_growing(path):
            continue
        rel = path.relative_to(root).as_posix()
        if "/" not in rel:
            continue
        folder, _, name = rel.partition("/")
        rows.append(
            {
                "rel": rel,
                "folder": folder,
                "name": name,
                "size": int(path.stat().st_size),
                "tags": _read_tags(path),
            }
        )
    rows.sort(key=lambda item: item["rel"].lower())
    return rows


def list_tags() -> list[dict]:
    counts: dict[str, int] = {}
    labels: dict[str, str] = {}
    for video in iter_videos():
        for tag in video["tags"]:
            key = tag.lower()
            labels.setdefault(key, tag)
            counts[key] = counts.get(key, 0) + 1
    return sorted(
        ({"id": labels[key], "title": labels[key], "count": counts[key]} for key in counts),
        key=lambda row: (-row["count"], row["title"].lower()),
    )


def videos_for_tags(selected: list[str] | None) -> list[dict]:
    """None or empty means every video. Several tags match if a video has any of them."""
    want = {str(tag).strip().lower() for tag in (selected or []) if str(tag).strip()}
    chosen = []
    for video in iter_videos():
        keys = {tag.lower() for tag in video["tags"]}
        if want and not (want & keys):
            continue
        chosen.append(video)
    return chosen
