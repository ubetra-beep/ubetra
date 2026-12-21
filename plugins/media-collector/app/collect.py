"""RedGIFs downloads into vault/redgifs/<creator>/ with .info.json sidecars."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .config import get_settings
from .jobs import Job, JobStatus
from .paths import creator_dir, redgifs_root, safe_segment

WATCH_RE = re.compile(r"redgifs\.com/watch/([A-Za-z0-9_-]+)", re.I)
USER_RE = re.compile(r"redgifs\.com/users/([A-Za-z0-9_-]+)", re.I)
NICHE_RE = re.compile(r"redgifs\.com/(?:niches|browse)/(?:[^?\s]*[?&]search=)?([A-Za-z0-9_+-]+)", re.I)


def looks_like_url(text: str) -> bool:
    return bool(re.match(r"^https?://", (text or "").strip(), re.I))


def resolve_query(query: str, kind: str, tag: str) -> tuple[str, str, str]:
    """Return (url, kind, tag)."""
    text = (query or "").strip()
    want_kind = (kind or "auto").strip().lower() or "auto"
    want_tag = (tag or "").strip()
    if not text:
        raise ValueError("query is required")

    if looks_like_url(text):
        host = urlparse(text).hostname or ""
        if "redgifs.com" not in host.lower():
            raise ValueError("only RedGIFs URLs are supported")
        if WATCH_RE.search(text):
            return text, "url", want_tag
        user = USER_RE.search(text)
        if user:
            return text, "creator", want_tag
        return text, want_kind if want_kind != "auto" else "url", want_tag

    handle = text.lstrip("@")
    if want_kind in {"tag", "niche"} or text.lower().startswith("tag:") or text.startswith("#"):
        niche = want_tag or text.split(":", 1)[-1].lstrip("#").strip()
        if not niche:
            raise ValueError("tag/niche is required")
        url = f"https://www.redgifs.com/browse?search={niche}"
        return url, "tag", niche
    if want_kind == "url":
        raise ValueError("URL required")
    safe_segment(handle, kind="creator")
    return f"https://www.redgifs.com/users/{handle}", "creator", want_tag


def _tag_filter(tag: str):
    want = tag.strip().lower()

    def _match(info, incomplete=False):
        if incomplete and not info.get("tags") and not info.get("categories"):
            return None
        raw = info.get("tags") or info.get("categories") or info.get("niches") or []
        if isinstance(raw, str):
            raw = [raw]
        if any(str(item).strip().lower() == want for item in raw):
            return None
        return f"missing tag {tag}"

    return _match


def download_redgifs(url: str, *, tag: str = "", limit: int = 5, job: Job | None = None) -> dict[str, Any]:
    import yt_dlp
    from yt_dlp.utils import DownloadError

    settings = get_settings()
    root = redgifs_root(settings.redgifs_dir)
    root.mkdir(parents=True, exist_ok=True)
    opts: dict[str, Any] = {
        "outtmpl": str(root / "%(uploader|creator|channel)s" / "%(title)s [%(id)s].%(ext)s"),
        "writeinfojson": True,
        "download_archive": str(root / "archive.txt"),
        "quiet": True,
        "no_warnings": False,
        "noprogress": True,
    }
    single = bool(WATCH_RE.search(url))
    if limit and limit > 0 and not single:
        opts["max_downloads"] = limit
    if tag:
        opts["match_filter"] = _tag_filter(tag)
    downloaded = {"n": 0}

    def _hook(status: dict) -> None:
        if job and job.cancel_requested:
            raise RuntimeError("cancelled")
        if status.get("status") == "finished":
            downloaded["n"] += 1
            filename = Path(str(status.get("filename") or "")).name
            if job and filename:
                job.log(f"Saved {filename}")

    opts["progress_hooks"] = [_hook]
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
    except DownloadError as exc:
        message = str(exc)
        if "Maximum number of downloads reached" not in message and "max-downloads" not in message.lower():
            raise RuntimeError(message) from exc
    note = f"Downloaded {downloaded['n']} file(s)"
    if tag and downloaded["n"] == 0:
        note = f"No videos matched tag {tag!r}"
    return {
        "tool": "yt-dlp",
        "path": str(root),
        "url": url,
        "tag": tag,
        "downloaded_batch": downloaded["n"],
        "output": note,
    }


def run_job(job: Job) -> None:
    if job.cancel_requested:
        job.set_status(JobStatus.cancelled)
        return
    job.set_status(JobStatus.running)
    job.log(f"Collecting {job.query}")
    try:
        url, kind, tag = resolve_query(job.query, job.kind, job.tag)
        job.kind = kind
        job.tag = tag
        job.log(f"Resolved {kind}: {url}")
        if tag:
            job.log(f"Only downloading videos tagged {tag}")
        job.result = download_redgifs(url, tag=tag, limit=job.limit, job=job)
        job.log(job.result.get("output") or "done")
        job.set_status(JobStatus.done)
    except Exception as exc:
        if job.cancel_requested or str(exc) == "cancelled":
            job.set_status(JobStatus.cancelled)
            job.log("Cancelled")
            return
        job.result = {"error": str(exc)}
        job.log(str(exc))
        job.set_status(JobStatus.failed)


def ensure_creator_layout(creator: str) -> Path:
    root = redgifs_root(get_settings().redgifs_dir)
    return creator_dir(root, creator, create=True)
