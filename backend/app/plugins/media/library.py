"""RedGIFs library: tags from sidecar info.json, videos counted per tag/niche."""
from __future__ import annotations

import json
from pathlib import Path

from ...services.redgifs_media import _is_growing, redgifs_root
from .paths import safe_segment

VIDEO_SUFFIXES = {".mp4", ".webm", ".mkv", ".mov", ".m4v"}


def _read_info(path: Path) -> dict:
    info = path.parent / f"{path.stem}.info.json"
    if not info.is_file():
        # yt-dlp sometimes writes title [id].info.json next to title [id].mp4
        alt = path.with_suffix(".info.json")
        info = alt if alt.is_file() else info
    if not info.is_file():
        return {}
    try:
        data = json.loads(info.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _normalize_tags(raw) -> list[str]:
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for item in raw:
        if isinstance(item, dict):
            label = str(item.get("name") or item.get("id") or item.get("title") or "").strip()
        else:
            label = str(item or "").strip()
        key = label.lower()
        if not label or key in seen:
            continue
        seen.add(key)
        out.append(label)
    return out


def read_tags(path: Path) -> list[str]:
    data = _read_info(path)
    tags = _normalize_tags(data.get("tags") or [])
    extra = _normalize_tags(data.get("categories") or data.get("niches") or [])
    enrichment = data.get("ubetra_enrichment") or {}
    if isinstance(enrichment, dict):
        extra.extend(_normalize_tags(enrichment.get("niches") or []))
    seen = {tag.lower() for tag in tags}
    for tag in extra:
        if tag.lower() not in seen:
            tags.append(tag)
            seen.add(tag.lower())
    return tags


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
        try:
            rel = path.relative_to(root).as_posix()
        except ValueError:
            continue
        if "/" not in rel:
            continue
        folder, _, name = rel.partition("/")
        if "/" in name:
            # Keep a single creator directory: vault/redgifs/<creator>/file
            continue
        try:
            safe_segment(folder, kind="creator")
            safe_segment(name, kind="file")
        except ValueError:
            continue
        info = _read_info(path)
        rows.append(
            {
                "rel": rel,
                "folder": folder,
                "creator": folder,
                "name": name,
                "title": str(info.get("title") or path.stem),
                "size": int(path.stat().st_size),
                "tags": read_tags(path),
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


def list_creators() -> list[dict]:
    counts: dict[str, int] = {}
    for video in iter_videos():
        counts[video["creator"]] = counts.get(video["creator"], 0) + 1
    return [
        {"id": name, "title": name.replace("|", " · ").replace("｜", " · "), "count": counts[name]}
        for name in sorted(counts, key=str.lower)
    ]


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


def search_videos(
    *,
    query: str = "",
    tags: list[str] | None = None,
    creator: str = "",
) -> list[dict]:
    rows = videos_for_tags(tags)
    creator_key = (creator or "").strip().lower()
    text = (query or "").strip().lower()
    out = []
    for video in rows:
        if creator_key and video["creator"].lower() != creator_key:
            continue
        if text:
            hay = " ".join(
                [
                    video["creator"],
                    video["name"],
                    video.get("title") or "",
                    " ".join(video["tags"]),
                ]
            ).lower()
            if text not in hay:
                continue
        out.append(video)
    return out
