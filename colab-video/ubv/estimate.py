from __future__ import annotations

from dataclasses import dataclass

from .spec import JobSpec

# Observed Colab rates, late 2026. Google does not publish a fixed table.
UNITS_PER_HOUR = {
    "CPU": 0.0,
    "T4": 1.19,
    "L4": 1.94,
    "A100": 5.40,
    "H100": 18.0,
    "G4": 8.71,
}

# Conservative wall-time guesses that include a cold weight download.
BASE_MINUTES = {
    ("text-to-video", "Lightricks/LTX-Video", "T4"): 22,
    ("text-to-video", "Lightricks/LTX-Video", "L4"): 16,
    ("image-to-video", "Lightricks/LTX-Video", "T4"): 24,
    ("image-to-video", "Lightricks/LTX-Video", "L4"): 17,
    ("text-to-video", "Wan-AI/Wan2.2-TI2V-5B-Diffusers", "T4"): 55,
    ("text-to-video", "Wan-AI/Wan2.2-TI2V-5B-Diffusers", "L4"): 35,
    ("image-to-video", "Wan-AI/Wan2.2-TI2V-5B-Diffusers", "T4"): 60,
    ("image-to-video", "Wan-AI/Wan2.2-TI2V-5B-Diffusers", "L4"): 38,
    ("upscale", "RealESRGAN_x4plus", "T4"): 10,
    ("upscale", "RealESRGAN_x4plus", "L4"): 8,
    ("upscale", "RealESRGAN_x4plus", "CPU"): 25,
    ("frame-interpolate", "rife-v4.6", "T4"): 12,
    ("frame-interpolate", "rife-v4.6", "L4"): 9,
    ("ffmpeg", "ffmpeg", "CPU"): 4,
    ("ffmpeg", "ffmpeg", "T4"): 4,
}


@dataclass
class Estimate:
    gpu: str
    minutes: float
    units: float
    units_per_hour: float
    notes: list[str]


def estimate_job(spec: JobSpec) -> Estimate:
    notes: list[str] = []
    key = (spec.type, spec.hf_model, spec.gpu)
    minutes = float(BASE_MINUTES.get(key, 20))
    frames = spec.resolved_frames() or 25
    width = spec.width or 512
    height = spec.height or 320
    pixels = width * height

    if spec.type in {"text-to-video", "image-to-video"}:
        minutes *= max(0.6, frames / 25.0)
        minutes *= max(0.7, pixels / (512 * 320))
        if spec.hf_model.startswith("Wan-AI/") and spec.gpu == "T4":
            notes.append(
                "Wan 2.2 TI2V-5B is tight on a Colab T4 (16 GB VRAM, ~13 GB host RAM). Prefer L4."
            )
        if spec.hf_model.startswith("Lightricks/") and spec.gpu == "T4":
            notes.append("LTX-Video 2B is the default T4 fit. Use float16; T4 has no bfloat16.")
    if spec.type == "upscale":
        scale = spec.scale or 2
        minutes *= max(1.0, scale / 2.0)
        notes.append("First run downloads Real-ESRGAN weights onto the Colab VM.")
    if spec.type == "ffmpeg" and spec.gpu == "CPU":
        notes.append("ffmpeg finish jobs can run on a CPU runtime and spend no GPU units.")

    rate = UNITS_PER_HOUR.get(spec.gpu, 1.19)
    units = round(rate * (minutes / 60.0), 3)
    notes.append(
        "Estimates include a cold model download. Later jobs on a Drive cache can be shorter."
    )
    notes.append("Idle runtimes still spend units. The CLI stops the session after download.")
    return Estimate(
        gpu=spec.gpu,
        minutes=round(minutes, 1),
        units=units,
        units_per_hour=rate,
        notes=notes,
    )
