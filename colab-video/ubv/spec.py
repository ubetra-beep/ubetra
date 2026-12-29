from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .paths import ALLOWED_GPUS, EXPENSIVE_GPUS
from .safety import SafetyError, check_prompt_text

JOB_TYPES = (
    "text-to-video",
    "image-to-video",
    "upscale",
    "frame-interpolate",
    "ffmpeg",
)

MODEL_ALIASES = {
    "ltx-video": "Lightricks/LTX-Video",
    "ltx": "Lightricks/LTX-Video",
    "Lightricks/LTX-Video": "Lightricks/LTX-Video",
    "wan-2.2-ti2v-5b": "Wan-AI/Wan2.2-TI2V-5B-Diffusers",
    "wan2.2-ti2v-5b": "Wan-AI/Wan2.2-TI2V-5B-Diffusers",
    "Wan-AI/Wan2.2-TI2V-5B-Diffusers": "Wan-AI/Wan2.2-TI2V-5B-Diffusers",
    "realesrgan-x4plus": "RealESRGAN_x4plus",
    "realesrgan": "RealESRGAN_x4plus",
    "RealESRGAN_x4plus": "RealESRGAN_x4plus",
    "rife": "rife-v4.6",
    "rife-v4.6": "rife-v4.6",
    "ffmpeg": "ffmpeg",
}

DEFAULT_MODELS = {
    "text-to-video": "ltx-video",
    "image-to-video": "ltx-video",
    "upscale": "realesrgan-x4plus",
    "frame-interpolate": "rife",
    "ffmpeg": "ffmpeg",
}

DEFAULT_GPU = {
    "text-to-video": "T4",
    "image-to-video": "T4",
    "upscale": "T4",
    "frame-interpolate": "T4",
    "ffmpeg": "CPU",
}


class SpecError(ValueError):
    pass


def _parse_resolution(value: Any) -> tuple[int, int] | None:
    if value is None or value == "":
        return None
    if isinstance(value, str):
        text = value.lower().replace(" ", "")
        if "x" in text:
            w, h = text.split("x", 1)
            return int(w), int(h)
        raise SpecError(f"resolution must look like 512x320, got {value!r}")
    if isinstance(value, (list, tuple)) and len(value) == 2:
        return int(value[0]), int(value[1])
    if isinstance(value, dict) and "width" in value and "height" in value:
        return int(value["width"]), int(value["height"])
    raise SpecError(f"unsupported resolution value: {value!r}")


def _as_input_map(value: Any) -> dict[str, str]:
    if value is None:
        return {}
    if isinstance(value, str):
        return {"video": value}
    if isinstance(value, list):
        out: dict[str, str] = {}
        for i, item in enumerate(value):
            if isinstance(item, str):
                key = "video" if i == 0 else f"input{i}"
                out[key] = item
            elif isinstance(item, dict):
                role = str(item.get("role") or item.get("name") or f"input{i}")
                path = item.get("path") or item.get("file")
                if not path:
                    raise SpecError(f"input entry missing path: {item!r}")
                out[role] = str(path)
            else:
                raise SpecError(f"unsupported input entry: {item!r}")
        return out
    if isinstance(value, dict):
        return {str(k): str(v) for k, v in value.items()}
    raise SpecError(f"unsupported inputs value: {value!r}")


@dataclass
class JobSpec:
    name: str
    type: str
    model: str
    prompt: str = ""
    negative: str = ""
    seed: int = 0
    resolution: tuple[int, int] | None = None
    fps: float | None = None
    frames: int | None = None
    duration: float | None = None
    inputs: dict[str, str] = field(default_factory=dict)
    gpu: str = "T4"
    output: str = "output.mp4"
    steps: int | None = None
    scale: int | None = None
    interpolate: int | None = None
    audio: str | None = None
    ffmpeg_args: list[str] = field(default_factory=list)
    guidance_scale: float | None = None
    allow_expensive_gpu: bool = False
    high_mem: bool = False
    notes: str = ""
    source_path: str = ""

    @property
    def width(self) -> int | None:
        return None if self.resolution is None else self.resolution[0]

    @property
    def height(self) -> int | None:
        return None if self.resolution is None else self.resolution[1]

    @property
    def hf_model(self) -> str:
        return MODEL_ALIASES.get(self.model, self.model)

    def resolved_frames(self) -> int | None:
        if self.frames:
            return int(self.frames)
        if self.duration and self.fps:
            raw = int(round(float(self.duration) * float(self.fps)))
            # LTX wants 8n+1 frames.
            if self.type in {"text-to-video", "image-to-video"} and self.hf_model.startswith(
                "Lightricks/"
            ):
                n = max(1, round((raw - 1) / 8))
                return 8 * n + 1
            return max(1, raw)
        return None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        if self.resolution is not None:
            data["resolution"] = [self.resolution[0], self.resolution[1]]
        data["hf_model"] = self.hf_model
        data["resolved_frames"] = self.resolved_frames()
        return data


def load_spec(path: str | Path, *, allow_expensive_gpu: bool = False) -> JobSpec:
    spec_path = Path(path).expanduser().resolve()
    if not spec_path.is_file():
        raise SpecError(f"job spec not found: {spec_path}")
    raw = yaml.safe_load(spec_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise SpecError("job spec must be a YAML mapping")
    return spec_from_dict(
        raw,
        source_path=str(spec_path),
        allow_expensive_gpu=allow_expensive_gpu,
    )


def spec_from_dict(
    raw: dict[str, Any],
    *,
    source_path: str = "",
    allow_expensive_gpu: bool = False,
) -> JobSpec:
    job_type = str(raw.get("type") or "").strip()
    if job_type not in JOB_TYPES:
        raise SpecError(f"type must be one of {JOB_TYPES}, got {job_type!r}")

    name = str(raw.get("name") or Path(source_path).stem or "job").strip()
    if not name:
        raise SpecError("name is required")

    model = str(raw.get("model") or DEFAULT_MODELS[job_type]).strip()
    gpu = str(raw.get("gpu") or DEFAULT_GPU[job_type]).strip().upper()
    expensive_ok = bool(raw.get("allow_expensive_gpu") or allow_expensive_gpu)
    if gpu in EXPENSIVE_GPUS and not expensive_ok:
        raise SpecError(
            f"GPU {gpu} is blocked by default. Use T4 or L4, or pass --allow-a100 "
            "only when James asked for that card."
        )
    if gpu not in ALLOWED_GPUS and not (gpu in EXPENSIVE_GPUS and expensive_ok):
        raise SpecError(f"unsupported gpu {gpu!r}; use T4, L4, or CPU")

    prompt = str(raw.get("prompt") or "")
    negative = str(raw.get("negative") or raw.get("negative_prompt") or "")
    try:
        check_prompt_text(prompt, negative, str(raw.get("notes") or ""))
    except SafetyError as exc:
        raise SpecError(str(exc)) from exc

    inputs = _as_input_map(raw.get("inputs"))
    if raw.get("audio"):
        inputs.setdefault("audio", str(raw["audio"]))

    resolution = _parse_resolution(raw.get("resolution"))
    fps = raw.get("fps")
    frames = raw.get("frames")
    duration = raw.get("duration")
    output = str(raw.get("output") or raw.get("output_name") or f"{name}.mp4")
    if "/" in output or output.startswith("."):
        raise SpecError("output must be a file name, not a path")

    spec = JobSpec(
        name=name,
        type=job_type,
        model=model,
        prompt=prompt,
        negative=negative,
        seed=int(raw.get("seed") or 0),
        resolution=resolution,
        fps=None if fps is None else float(fps),
        frames=None if frames is None else int(frames),
        duration=None if duration is None else float(duration),
        inputs=inputs,
        gpu=gpu,
        output=output,
        steps=None if raw.get("steps") is None else int(raw["steps"]),
        scale=None if raw.get("scale") is None else int(raw["scale"]),
        interpolate=None if raw.get("interpolate") is None else int(raw["interpolate"]),
        audio=None if raw.get("audio") is None else str(raw["audio"]),
        ffmpeg_args=[str(x) for x in (raw.get("ffmpeg_args") or [])],
        guidance_scale=(
            None if raw.get("guidance_scale") is None else float(raw["guidance_scale"])
        ),
        allow_expensive_gpu=expensive_ok,
        high_mem=bool(raw.get("high_mem", gpu == "T4" and job_type in {"text-to-video", "image-to-video"})),
        notes=str(raw.get("notes") or ""),
        source_path=source_path,
    )
    _validate_job(spec)
    return spec


def _validate_job(spec: JobSpec) -> None:
    if spec.type == "text-to-video" and not spec.prompt.strip():
        raise SpecError("text-to-video jobs need a prompt")
    if spec.type == "image-to-video":
        if not spec.prompt.strip():
            raise SpecError("image-to-video jobs need a prompt")
        if "image" not in spec.inputs and "video" not in spec.inputs:
            raise SpecError("image-to-video jobs need inputs.image")
    if spec.type in {"upscale", "frame-interpolate"}:
        if "video" not in spec.inputs and "image" not in spec.inputs:
            raise SpecError(f"{spec.type} jobs need inputs.video")
    if spec.type == "ffmpeg" and not spec.inputs and not spec.ffmpeg_args:
        raise SpecError("ffmpeg jobs need inputs or ffmpeg_args")
    if spec.resolution:
        w, h = spec.resolution
        if w < 64 or h < 64:
            raise SpecError("resolution is too small")
        if spec.type in {"text-to-video", "image-to-video"}:
            if w % 32 or h % 32:
                raise SpecError("generation resolution must be divisible by 32")
    frames = spec.resolved_frames()
    if spec.type in {"text-to-video", "image-to-video"} and frames:
        if spec.hf_model.startswith("Lightricks/") and (frames - 1) % 8:
            raise SpecError("LTX-Video frames must be 8n+1 (for example 25 or 33)")
    if spec.gpu == "CPU" and spec.type in {"text-to-video", "image-to-video"}:
        raise SpecError("text/image-to-video needs a GPU")
    if spec.hf_model.startswith("Wan-AI/") and spec.gpu == "T4":
        # Allowed, but tight. Spec can still request it; estimate will warn.
        pass
