from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ubv.builder import build_script
from ubv.estimate import estimate_job
from ubv.spec import SpecError, load_spec, spec_from_dict

ROOT = Path(__file__).resolve().parents[1]
JOBS = ROOT / "jobs"


class SpecTests(unittest.TestCase):
    def test_smoke_t2v_loads(self) -> None:
        spec = load_spec(JOBS / "smoke-t2v-scenery.yaml")
        self.assertEqual(spec.type, "text-to-video")
        self.assertEqual(spec.gpu, "T4")
        self.assertEqual(spec.resolution, (512, 320))
        self.assertEqual(spec.resolved_frames(), 25)
        self.assertEqual(spec.hf_model, "Lightricks/LTX-Video")

    def test_rejects_minor_prompt(self) -> None:
        with self.assertRaises(SpecError):
            spec_from_dict(
                {
                    "name": "bad",
                    "type": "text-to-video",
                    "prompt": "a child playing in a park",
                    "gpu": "T4",
                }
            )

    def test_rejects_a100_by_default(self) -> None:
        with self.assertRaises(SpecError):
            spec_from_dict(
                {
                    "name": "big",
                    "type": "text-to-video",
                    "prompt": "empty lake at dawn, no people",
                    "gpu": "A100",
                }
            )

    def test_ltx_frames_must_be_8n_plus_1(self) -> None:
        with self.assertRaises(SpecError):
            spec_from_dict(
                {
                    "name": "bad-frames",
                    "type": "text-to-video",
                    "prompt": "empty lake at dawn, no people",
                    "resolution": "512x320",
                    "frames": 24,
                    "gpu": "T4",
                }
            )


class EstimateAndBuildTests(unittest.TestCase):
    def test_estimate_t4_smoke(self) -> None:
        spec = load_spec(JOBS / "smoke-t2v-scenery.yaml")
        estimate = estimate_job(spec)
        self.assertEqual(estimate.gpu, "T4")
        self.assertGreater(estimate.units, 0)
        self.assertGreater(estimate.minutes, 5)

    def test_build_script_embeds_job(self) -> None:
        spec = load_spec(JOBS / "smoke-t2v-scenery.yaml")
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "job.py"
            build_script(spec, dest)
            text = dest.read_text(encoding="utf-8")
            self.assertIn("JOB = _ubv_json.loads(", text)
            self.assertIn("Lightricks/LTX-Video", text)
            self.assertIn("def run_ltx", text)
            compile(text, "job.py", "exec")
            ns: dict = {}
            header = text.split('"""Self-contained Colab runtime', 1)[0]
            exec(header, ns)
            self.assertEqual(ns["JOB"]["name"], "smoke-t2v-scenery")
            self.assertEqual(ns["JOB"]["seed"], 42)

    def test_ffmpeg_cpu_estimate(self) -> None:
        spec = load_spec(JOBS / "example-ffmpeg-mux.yaml")
        estimate = estimate_job(spec)
        self.assertEqual(spec.gpu, "CPU")
        self.assertEqual(estimate.units, 0.0)


if __name__ == "__main__":
    unittest.main()
