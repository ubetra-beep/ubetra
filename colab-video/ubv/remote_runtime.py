#!/usr/bin/env python3
"""Self-contained Colab runtime for one UBETRA video job.

The local CLI prepends JOB = {...} and ships this file to the VM.
Weights stay on the Colab VM (or an optional Drive cache). Nothing is
downloaded onto Docker-SVR.
"""
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

# JOB is injected by the builder.
JOB = globals().get("JOB") or {}

ROOT = Path("/content/ubetra-video")
INPUTS = ROOT / "inputs"
OUTPUTS = ROOT / "outputs"
CACHE = ROOT / "cache"
DRIVE_CACHE = Path("/content/drive/MyDrive/ubetra-colab-video")


def log(msg: str) -> None:
    print(f"[ubv] {msg}", flush=True)


def run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    log("exec " + " ".join(cmd))
    return subprocess.run(cmd, check=True, **kwargs)


def pip_install(packages: list[str]) -> None:
    run([sys.executable, "-m", "pip", "install", *packages])


def cache_root() -> Path:
    if DRIVE_CACHE.is_dir():
        target = DRIVE_CACHE / "hf"
        target.mkdir(parents=True, exist_ok=True)
        log(f"using Drive weight cache {target}")
        return target
    target = CACHE / "hf"
    target.mkdir(parents=True, exist_ok=True)
    log(f"using VM weight cache {target} (gone when the session stops)")
    return target


def setup_env() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    INPUTS.mkdir(parents=True, exist_ok=True)
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    hf = cache_root()
    os.environ["HF_HOME"] = str(hf)
    os.environ["HUGGINGFACE_HUB_CACHE"] = str(hf / "hub")
    os.environ["TRANSFORMERS_CACHE"] = str(hf / "transformers")
    os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "0"


def nvidia_info() -> dict:
    info = {"gpu_name": None, "vram_total_mb": None, "cuda": False}
    try:
        import torch

        info["cuda"] = bool(torch.cuda.is_available())
        if info["cuda"]:
            info["gpu_name"] = torch.cuda.get_device_name(0)
            props = torch.cuda.get_device_properties(0)
            info["vram_total_mb"] = int(props.total_memory / (1024 * 1024))
    except Exception as exc:  # noqa: BLE001
        info["error"] = str(exc)
    try:
        smi = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
            text=True,
        ).strip()
        info["nvidia_smi"] = smi
    except Exception:
        pass
    return info


def pick_dtype():
    import torch

    if not torch.cuda.is_available():
        return torch.float32
    name = torch.cuda.get_device_name(0).upper()
    # T4 / Turing: float16. L4 / Ampere+: bfloat16 is preferred.
    if "T4" in name or "TURING" in name:
        return torch.float16
    if torch.cuda.is_bf16_supported():
        return torch.bfloat16
    return torch.float16


def input_path(role: str) -> Path:
    mapping = JOB.get("remote_inputs") or {}
    if role in mapping:
        path = Path(mapping[role])
        if path.is_file():
            return path
    # Fall back to a file uploaded under the original basename.
    local = (JOB.get("inputs") or {}).get(role)
    if local:
        candidate = INPUTS / Path(local).name
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"missing uploaded input for role {role!r}")


def ffmpeg_bin() -> str:
    return shutil.which("ffmpeg") or "ffmpeg"


def ffprobe_bin() -> str:
    return shutil.which("ffprobe") or "ffprobe"


def probe(path: Path) -> dict:
    raw = subprocess.check_output(
        [
            ffprobe_bin(),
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


def encode_frames(frames, out_path: Path, fps: float) -> None:
    from diffusers.utils import export_to_video

    export_to_video(frames, str(out_path), fps=fps)


def maybe_offload(pipe) -> None:
    try:
        pipe.enable_model_cpu_offload()
        log("enabled model CPU offload")
        return
    except Exception as exc:  # noqa: BLE001
        log(f"cpu offload unavailable ({exc}); moving pipeline to CUDA")
    pipe.to("cuda")


def run_ltx(job: dict, out_path: Path) -> None:
    pip_install(
        [
            "diffusers>=0.32.0",
            "transformers>=4.44.0",
            "accelerate>=0.33.0",
            "sentencepiece",
            "protobuf>=7.0.0",
            "imageio",
            "imageio-ffmpeg",
            "safetensors",
            "huggingface_hub",
        ]
    )
    # Colab's protobuf runtime can lag the sentencepiece gencode shipped with T5.
    pip_install(["-U", "protobuf>=7.0.0", "sentencepiece"])
    import torch
    from diffusers import LTXImageToVideoPipeline, LTXPipeline
    from PIL import Image

    dtype = pick_dtype()
    model_id = job.get("hf_model") or "Lightricks/LTX-Video"
    width = int((job.get("resolution") or [512, 320])[0])
    height = int((job.get("resolution") or [512, 320])[1])
    frames = int(job.get("resolved_frames") or job.get("frames") or 25)
    fps = float(job.get("fps") or 8)
    steps = int(job.get("steps") or 20)
    seed = int(job.get("seed") or 0)
    guidance = job.get("guidance_scale")
    if guidance is None:
        guidance = 3.0

    generator = torch.Generator(device="cpu").manual_seed(seed)
    prompt = job.get("prompt") or ""
    negative = job.get("negative") or "worst quality, inconsistent motion, blurry, jittery, distorted"

    if job["type"] == "image-to-video":
        log(f"loading LTX I2V pipeline {model_id} dtype={dtype}")
        pipe = LTXImageToVideoPipeline.from_pretrained(
            model_id, torch_dtype=dtype, low_cpu_mem_usage=True
        )
        maybe_offload(pipe)
        image = Image.open(input_path("image")).convert("RGB").resize((width, height))
        log(f"I2V {width}x{height} frames={frames} steps={steps} seed={seed}")
        result = pipe(
            image=image,
            prompt=prompt,
            negative_prompt=negative,
            width=width,
            height=height,
            num_frames=frames,
            num_inference_steps=steps,
            guidance_scale=float(guidance),
            generator=generator,
        )
    else:
        log(f"loading LTX T2V pipeline {model_id} dtype={dtype}")
        pipe = LTXPipeline.from_pretrained(
            model_id, torch_dtype=dtype, low_cpu_mem_usage=True
        )
        maybe_offload(pipe)
        log(f"T2V {width}x{height} frames={frames} steps={steps} seed={seed}")
        result = pipe(
            prompt=prompt,
            negative_prompt=negative,
            width=width,
            height=height,
            num_frames=frames,
            num_inference_steps=steps,
            guidance_scale=float(guidance),
            generator=generator,
        )
    encode_frames(result.frames[0], out_path, fps=fps)


def run_wan(job: dict, out_path: Path) -> None:
    pip_install(
        [
            "git+https://github.com/huggingface/diffusers",
            "transformers>=4.44.0",
            "accelerate>=0.33.0",
            "sentencepiece",
            "protobuf>=7.0.0",
            "imageio",
            "imageio-ffmpeg",
            "safetensors",
            "ftfy",
        ]
    )
    import torch
    from diffusers import AutoencoderKLWan, WanImageToVideoPipeline, WanPipeline
    from diffusers.utils import export_to_video
    from PIL import Image

    dtype = pick_dtype()
    model_id = job.get("hf_model") or "Wan-AI/Wan2.2-TI2V-5B-Diffusers"
    width = int((job.get("resolution") or [832, 480])[0])
    height = int((job.get("resolution") or [832, 480])[1])
    frames = int(job.get("resolved_frames") or job.get("frames") or 49)
    fps = float(job.get("fps") or 16)
    steps = int(job.get("steps") or 20)
    seed = int(job.get("seed") or 0)
    guidance = float(job.get("guidance_scale") or 5.0)
    generator = torch.Generator(device="cpu").manual_seed(seed)

    log(f"loading Wan VAE/pipeline {model_id} dtype={dtype}")
    vae = AutoencoderKLWan.from_pretrained(model_id, subfolder="vae", torch_dtype=torch.float32)
    if job["type"] == "image-to-video":
        pipe = WanImageToVideoPipeline.from_pretrained(model_id, vae=vae, torch_dtype=dtype)
        maybe_offload(pipe)
        image = Image.open(input_path("image")).convert("RGB")
        result = pipe(
            image=image,
            prompt=job.get("prompt") or "",
            negative_prompt=job.get("negative") or "",
            height=height,
            width=width,
            num_frames=frames,
            num_inference_steps=steps,
            guidance_scale=guidance,
            generator=generator,
        )
    else:
        pipe = WanPipeline.from_pretrained(model_id, vae=vae, torch_dtype=dtype)
        maybe_offload(pipe)
        result = pipe(
            prompt=job.get("prompt") or "",
            negative_prompt=job.get("negative") or "",
            height=height,
            width=width,
            num_frames=frames,
            num_inference_steps=steps,
            guidance_scale=guidance,
            generator=generator,
        )
    export_to_video(result.frames[0], str(out_path), fps=fps)


def _download(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.stat().st_size > 1000:
        log(f"weight already present {dest}")
        return dest
    log(f"downloading {url}")
    run(["wget", "-q", "-O", str(dest), url])
    return dest


def _rrdb_modules():
    import torch
    from torch import nn
    from torch.nn import functional as F

    class ResidualDenseBlock(nn.Module):
        def __init__(self, num_feat=64, num_grow_ch=32):
            super().__init__()
            self.conv1 = nn.Conv2d(num_feat, num_grow_ch, 3, 1, 1)
            self.conv2 = nn.Conv2d(num_feat + num_grow_ch, num_grow_ch, 3, 1, 1)
            self.conv3 = nn.Conv2d(num_feat + 2 * num_grow_ch, num_grow_ch, 3, 1, 1)
            self.conv4 = nn.Conv2d(num_feat + 3 * num_grow_ch, num_grow_ch, 3, 1, 1)
            self.conv5 = nn.Conv2d(num_feat + 4 * num_grow_ch, num_feat, 3, 1, 1)
            self.lrelu = nn.LeakyReLU(negative_slope=0.2, inplace=True)

        def forward(self, x):
            x1 = self.lrelu(self.conv1(x))
            x2 = self.lrelu(self.conv2(torch.cat((x, x1), 1)))
            x3 = self.lrelu(self.conv3(torch.cat((x, x1, x2), 1)))
            x4 = self.lrelu(self.conv4(torch.cat((x, x1, x2, x3), 1)))
            x5 = self.conv5(torch.cat((x, x1, x2, x3, x4), 1))
            return x5 * 0.2 + x

    class RRDB(nn.Module):
        def __init__(self, num_feat, num_grow_ch=32):
            super().__init__()
            self.rdb1 = ResidualDenseBlock(num_feat, num_grow_ch)
            self.rdb2 = ResidualDenseBlock(num_feat, num_grow_ch)
            self.rdb3 = ResidualDenseBlock(num_feat, num_grow_ch)

        def forward(self, x):
            out = self.rdb1(x)
            out = self.rdb2(out)
            out = self.rdb3(out)
            return out * 0.2 + x

    class RRDBNet(nn.Module):
        def __init__(self, num_in_ch=3, num_out_ch=3, scale=4, num_feat=64, num_block=23, num_grow_ch=32):
            super().__init__()
            self.scale = scale
            self.conv_first = nn.Conv2d(num_in_ch, num_feat, 3, 1, 1)
            self.body = nn.Sequential(*[RRDB(num_feat, num_grow_ch) for _ in range(num_block)])
            self.conv_body = nn.Conv2d(num_feat, num_feat, 3, 1, 1)
            self.conv_up1 = nn.Conv2d(num_feat, num_feat, 3, 1, 1)
            self.conv_up2 = nn.Conv2d(num_feat, num_feat, 3, 1, 1)
            self.conv_hr = nn.Conv2d(num_feat, num_feat, 3, 1, 1)
            self.conv_last = nn.Conv2d(num_feat, num_out_ch, 3, 1, 1)
            self.lrelu = nn.LeakyReLU(negative_slope=0.2, inplace=True)

        def forward(self, x):
            feat = self.conv_first(x)
            body_feat = self.conv_body(self.body(feat))
            feat = feat + body_feat
            feat = self.lrelu(self.conv_up1(F.interpolate(feat, scale_factor=2, mode="nearest")))
            feat = self.lrelu(self.conv_up2(F.interpolate(feat, scale_factor=2, mode="nearest")))
            return self.conv_last(self.lrelu(self.conv_hr(feat)))

    return RRDBNet


def _load_realesrgan(scale: int):
    import torch

    weights_dir = CACHE / "realesrgan"
    if DRIVE_CACHE.is_dir():
        weights_dir = DRIVE_CACHE / "realesrgan"
    weights_dir.mkdir(parents=True, exist_ok=True)
    weight = _download(
        "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth",
        weights_dir / "RealESRGAN_x4plus.pth",
    )
    RRDBNet = _rrdb_modules()
    model = RRDBNet(num_in_ch=3, num_out_ch=3, num_feat=64, num_block=23, num_grow_ch=32, scale=4)
    try:
        payload = torch.load(str(weight), map_location="cpu", weights_only=True)
    except TypeError:
        payload = torch.load(str(weight), map_location="cpu")
    state = payload.get("params_ema") or payload.get("params") or payload
    model.load_state_dict(state, strict=True)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model.eval()
    model.to(device)
    if device.type == "cuda":
        model.half()
    return model, device, 4


def run_upscale(job: dict, out_path: Path) -> None:
    src = input_path("video") if "video" in (job.get("inputs") or {}) else input_path("image")
    scale = int(job.get("scale") or 2)
    fps = job.get("fps")
    work = ROOT / "frames_up"
    if work.exists():
        shutil.rmtree(work)
    raw_dir = work / "in"
    up_dir = work / "out"
    raw_dir.mkdir(parents=True)
    up_dir.mkdir(parents=True)

    probe_info = probe(src)
    video_stream = next(s for s in probe_info["streams"] if s.get("codec_type") == "video")
    src_fps = fps or eval_fps(video_stream.get("r_frame_rate") or "8/1")
    run(
        [
            ffmpeg_bin(),
            "-y",
            "-i",
            str(src),
            str(raw_dir / "frame_%06d.png"),
        ]
    )
    try:
        import cv2  # noqa: F401
    except ImportError:
        pip_install(["opencv-python-headless"])
        import cv2
    import torch

    model, device, netscale = _load_realesrgan(scale)
    frames = sorted(raw_dir.glob("frame_*.png"))
    log(f"upscaling {len(frames)} frames x{scale} with RealESRGAN_x4plus")
    for i, frame_path in enumerate(frames, start=1):
        img = cv2.imread(str(frame_path), cv2.IMREAD_COLOR)
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB).astype("float32") / 255.0
        tensor = torch.from_numpy(rgb).permute(2, 0, 1).unsqueeze(0)
        tensor = tensor.to(device)
        if device.type == "cuda":
            tensor = tensor.half()
        with torch.no_grad():
            pred = model(tensor).float().clamp(0, 1)
        out = pred.squeeze(0).permute(1, 2, 0).cpu().numpy()
        out = (out * 255.0).round().astype("uint8")
        out = cv2.cvtColor(out, cv2.COLOR_RGB2BGR)
        if scale != netscale:
            h, w = img.shape[:2]
            out = cv2.resize(out, (w * scale, h * scale), interpolation=cv2.INTER_AREA)
        cv2.imwrite(str(up_dir / frame_path.name), out)
        if i == 1 or i == len(frames) or i % 5 == 0:
            log(f"upscaled {i}/{len(frames)}")

    cmd = [
        ffmpeg_bin(),
        "-y",
        "-framerate",
        str(src_fps),
        "-i",
        str(up_dir / "frame_%06d.png"),
        "-i",
        str(src),
        "-map",
        "0:v:0",
        "-map",
        "1:a?",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-crf",
        "18",
        "-c:a",
        "aac",
        "-shortest",
        str(out_path),
    ]
    run(cmd)


def eval_fps(rate: str) -> float:
    if "/" in str(rate):
        num, den = str(rate).split("/", 1)
        den_f = float(den) or 1.0
        return float(num) / den_f
    return float(rate)


def run_rife(job: dict, out_path: Path) -> None:
    src = input_path("video")
    multi = int(job.get("interpolate") or 2)
    repo = CACHE / "Practical-RIFE"
    if not repo.is_dir():
        run(["git", "clone", "--depth", "1", "https://github.com/hzwer/Practical-RIFE.git", str(repo)])
    weights = repo / "train_log"
    weights.mkdir(parents=True, exist_ok=True)
    flownet = weights / "flownet.pkl"
    if not flownet.is_file():
        # Official Practical-RIFE weights are published with the repo releases / Drive.
        # Try the commonly mirrored checkpoint used by the inference script.
        try:
            _download(
                "https://github.com/hzwer/Practical-RIFE/raw/main/train_log/flownet.pkl",
                flownet,
            )
        except Exception:
            log("could not fetch flownet.pkl from GitHub; trying Hugging Face mirror")
            pip_install(["huggingface_hub"])
            from huggingface_hub import hf_hub_download

            downloaded = hf_hub_download(
                repo_id="AlexWortega/RIFE",
                filename="flownet.pkl",
                local_dir=str(weights),
            )
            shutil.copy(downloaded, flownet)
    pip_install(["torch", "numpy", "opencv-python-headless", "tqdm", "sk-video"])
    fps = job.get("fps")
    cmd = [
        sys.executable,
        str(repo / "inference_video.py"),
        f"--multi={multi}",
        f"--video={src}",
        f"--output={out_path}",
    ]
    if fps:
        cmd.append(f"--fps={fps}")
    run(cmd, cwd=str(repo))


def run_ffmpeg(job: dict, out_path: Path) -> None:
    inputs = job.get("inputs") or {}
    remote_inputs = job.get("remote_inputs") or {}
    args = list(job.get("ffmpeg_args") or [])
    cmd = [ffmpeg_bin(), "-y"]
    # Stable order: video files first, then audio, then anything else.
    ordered_roles = []
    for role in ("video", "video2", "concat", "audio"):
        if role in inputs or role in remote_inputs:
            ordered_roles.append(role)
    for role in list(inputs) + list(remote_inputs):
        if role not in ordered_roles:
            ordered_roles.append(role)
    seen = set()
    for role in ordered_roles:
        if role in seen:
            continue
        seen.add(role)
        try:
            path = input_path(role)
        except FileNotFoundError:
            continue
        cmd.extend(["-i", str(path)])
    if args:
        cmd.extend(args)
    else:
        # Default finish: re-encode H.264 + AAC, keep first audio if present.
        cmd.extend(
            [
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-crf",
                "18",
                "-c:a",
                "aac",
                "-movflags",
                "+faststart",
            ]
        )
    cmd.append(str(out_path))
    run(cmd)


def write_result(payload: dict) -> None:
    path = OUTPUTS / "result.json"
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    log(f"wrote {path}")


def main() -> int:
    started = time.time()
    setup_env()
    if not JOB:
        raise SystemExit("JOB payload missing; this script must be generated by ubv")
    log(f"job {JOB.get('name')} type={JOB.get('type')} model={JOB.get('model')}")
    gpu = nvidia_info()
    log(f"gpu info {gpu}")
    out_path = OUTPUTS / JOB["output"]
    try:
        job_type = JOB["type"]
        model = str(JOB.get("hf_model") or JOB.get("model") or "")
        if job_type in {"text-to-video", "image-to-video"}:
            if model.startswith("Wan-AI/"):
                run_wan(JOB, out_path)
            else:
                run_ltx(JOB, out_path)
        elif job_type == "upscale":
            run_upscale(JOB, out_path)
        elif job_type == "frame-interpolate":
            run_rife(JOB, out_path)
        elif job_type == "ffmpeg":
            run_ffmpeg(JOB, out_path)
        else:
            raise RuntimeError(f"unsupported job type {job_type}")
        if not out_path.is_file():
            raise RuntimeError(f"expected output missing: {out_path}")
        probe_info = probe(out_path)
        elapsed = round(time.time() - started, 2)
        write_result(
            {
                "ok": True,
                "name": JOB.get("name"),
                "type": job_type,
                "model": JOB.get("model"),
                "hf_model": JOB.get("hf_model"),
                "seed": JOB.get("seed"),
                "gpu_requested": JOB.get("gpu"),
                "gpu": gpu,
                "runtime_seconds": elapsed,
                "output": str(out_path),
                "ffprobe": probe_info,
            }
        )
        log(f"done in {elapsed}s -> {out_path}")
        return 0
    except Exception as exc:  # noqa: BLE001
        elapsed = round(time.time() - started, 2)
        write_result(
            {
                "ok": False,
                "error": str(exc),
                "traceback": traceback.format_exc(),
                "runtime_seconds": elapsed,
                "gpu": gpu,
                "name": JOB.get("name"),
            }
        )
        log(f"FAILED after {elapsed}s: {exc}")
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
