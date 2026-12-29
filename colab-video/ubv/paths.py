from __future__ import annotations

import os
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent
PIPELINE_ROOT = PACKAGE_ROOT.parent
JOBS_DIR = PIPELINE_ROOT / "jobs"
WORK_DIR = PIPELINE_ROOT / ".work"
REMOTE_RUNTIME = PACKAGE_ROOT / "remote_runtime.py"

DEFAULT_OUTPUT_ROOT = Path(
    os.environ.get("UBV_OUTPUT_ROOT", "/home/james/video-jobs/ubetra")
)
COLAB_SVR = Path(os.environ.get("UBV_COLAB_SVR", str(Path.home() / ".local/bin/colab-svr")))
REMOTE_ROOT = "/content/ubetra-video"
ALLOWED_GPUS = ("T4", "L4", "CPU")
EXPENSIVE_GPUS = ("A100", "H100", "G4")
