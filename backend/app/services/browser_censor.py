"""Server fallback classifier for the Edge/Tampermonkey browser censor.

Runs the same NSFW MobileNet v2 model the web app uses on-device (exported to
ONNX) on CPU with onnxruntime. Image bytes are decoded in memory and dropped
right after inference; nothing is written to disk or logged.
"""

from __future__ import annotations

import io
import threading
import time
from pathlib import Path

MODEL_PATH = Path(__file__).resolve().parents[1] / "assets" / "nsfw_mobilenet_v2.onnx"
LABELS = ("Drawing", "Hentai", "Neutral", "Porn", "Sexy")
INPUT_SIZE = 224
MAX_PIXELS = 60_000_000

_session = None
_lock = threading.Lock()
_infer_lock = threading.Lock()


class ClassifierUnavailable(RuntimeError):
    pass


class InvalidImage(ValueError):
    pass


def _get_session():
    global _session
    if _session is not None:
        return _session
    with _lock:
        if _session is None:
            try:
                import onnxruntime as ort
            except ImportError as exc:  # pragma: no cover
                raise ClassifierUnavailable("onnxruntime is not installed") from exc
            if not MODEL_PATH.is_file():
                raise ClassifierUnavailable("censor model file is missing")
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = 2
            opts.inter_op_num_threads = 1
            opts.log_severity_level = 3
            _session = ort.InferenceSession(str(MODEL_PATH), sess_options=opts, providers=["CPUExecutionProvider"])
    return _session


def classify_bytes(data: bytes) -> dict:
    """Return {scores: {label: prob}, ms: float, backend: "server-cpu"}."""
    import numpy as np
    from PIL import Image, ImageOps, UnidentifiedImageError

    started = time.perf_counter()
    session = _get_session()
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.width * im.height > MAX_PIXELS:
                raise InvalidImage("image too large")
            im = ImageOps.exif_transpose(im)
            if im.mode in ("RGBA", "LA", "P"):
                im = im.convert("RGBA")
                bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
                im = Image.alpha_composite(bg, im)
            im = im.convert("RGB")
            # nsfwjs stretches to 224x224 with bilinear resize.
            im = im.resize((INPUT_SIZE, INPUT_SIZE), Image.BILINEAR)
            arr = np.asarray(im, dtype=np.float32) / 255.0
    except InvalidImage:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise InvalidImage("could not decode image") from exc
    batch = arr[None, ...]
    with _infer_lock:
        out = session.run(None, {session.get_inputs()[0].name: batch})[0][0]
    scores = {label: round(float(out[i]), 5) for i, label in enumerate(LABELS)}
    return {
        "scores": scores,
        "ms": round((time.perf_counter() - started) * 1000, 1),
        "backend": "server-cpu",
    }


def warm_up() -> None:
    try:
        _get_session()
    except Exception:
        pass
