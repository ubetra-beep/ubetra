from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path


class VerifyError(RuntimeError):
    pass


def ffprobe(path: Path) -> dict:
    probe = shutil.which("ffprobe")
    if not probe:
        raise VerifyError("ffprobe is not installed on this machine")
    raw = subprocess.check_output(
        [
            probe,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        text=True,
    )
    return json.loads(raw)


def video_summary(probe: dict) -> dict:
    streams = probe.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fmt = probe.get("format") or {}
    duration = None
    if fmt.get("duration") is not None:
        duration = float(fmt["duration"])
    elif video and video.get("duration") is not None:
        duration = float(video["duration"])
    fps = None
    if video and video.get("r_frame_rate"):
        rate = video["r_frame_rate"]
        if "/" in rate:
            num, den = rate.split("/", 1)
            fps = float(num) / float(den or 1)
        else:
            fps = float(rate)
    return {
        "width": None if video is None else video.get("width"),
        "height": None if video is None else video.get("height"),
        "codec": None if video is None else video.get("codec_name"),
        "fps": fps,
        "duration": duration,
        "nb_frames": None if video is None else video.get("nb_frames"),
        "has_audio": audio is not None,
        "size_bytes": int(fmt["size"]) if fmt.get("size") else None,
    }


def verify_video(path: Path) -> dict:
    if not path.is_file():
        raise VerifyError(f"output video missing: {path}")
    if path.stat().st_size < 1000:
        raise VerifyError(f"output video is too small: {path}")
    probe = ffprobe(path)
    summary = video_summary(probe)
    if not summary["width"] or not summary["height"]:
        raise VerifyError(f"ffprobe found no video stream in {path}")
    if summary["duration"] is not None and summary["duration"] <= 0:
        raise VerifyError(f"ffprobe reported non-positive duration for {path}")
    return {"probe": probe, "summary": summary}


def extract_frame(video: Path, dest: Path, seconds: float = 0.4) -> Path:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise VerifyError("ffmpeg is not installed on this machine")
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-ss",
            str(seconds),
            "-i",
            str(video),
            "-frames:v",
            "1",
            str(dest),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if not dest.is_file():
        raise VerifyError(f"failed to extract frame to {dest}")
    return dest
