"""Cache a short first-frames preview clip with ffmpeg."""
from __future__ import annotations

import hashlib
import shutil
import subprocess
from pathlib import Path

from ...config import DATA_DIR
from .playback import PREVIEW_SECONDS

PREVIEW_DIR = DATA_DIR / "media-previews"


def preview_cache_path(source: Path) -> Path:
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    stamp = f"{source.resolve()}|{source.stat().st_mtime_ns}|{source.stat().st_size}|{PREVIEW_SECONDS}"
    digest = hashlib.sha256(stamp.encode("utf-8")).hexdigest()[:24]
    return PREVIEW_DIR / f"{digest}.mp4"


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def ensure_preview(source: Path) -> Path:
    dest = preview_cache_path(source)
    if dest.is_file() and dest.stat().st_size > 0:
        return dest
    if not ffmpeg_available():
        raise RuntimeError("ffmpeg is required to build preview clips")
    tmp = dest.with_suffix(".tmp.mp4")
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(source),
        "-t",
        str(PREVIEW_SECONDS),
        "-an",
        "-vf",
        "scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-movflags",
        "+faststart",
        "-pix_fmt",
        "yuv420p",
        str(tmp),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if proc.returncode != 0 or not tmp.is_file() or tmp.stat().st_size <= 0:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
        detail = (proc.stderr or proc.stdout or "ffmpeg failed")[-400:]
        raise RuntimeError(detail)
    tmp.replace(dest)
    return dest
