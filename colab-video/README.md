# UBETRA Colab video jobs

Private, reusable GPU pipeline for UBETRA image and video generation. Jobs run on a Google Colab VM through `~/.local/bin/colab-svr`. Outputs stay on this machine under `/home/james/video-jobs/ubetra/`. Nothing is published, and model weights are never stored on Docker-SVR.

This folder is the whole pipeline. It is not wired into the running UBETRA app.

## Rules

- Adult-only. Fictional adult characters only. No deepfakes of real people. No minors.
- Always call Colab as `~/.local/bin/colab-svr`. Plain `colab` does not use the file keyring on this server.
- Check the balance first. Google AI Pro includes 200 compute units per month.
- Smallest GPU that fits: T4, then L4. A100/H100 stay blocked unless James asks (`--allow-a100`).
- T4 jobs default to a high-RAM shape. A standard T4 VM has about 12–13 GB host RAM and can kill the kernel while weights load.
- SSH forwards only. No public tunnels, `--share`, ngrok, or Cloudflare.
- This Colab account allows **one** active session. `ubv run` refuses to start if any session is already listed.
- Stop only sessions you started. Idle VMs still spend units.
- Do not commit clips, frames, sidecars, or anything under `/home/james/video-jobs/`.

## Setup

On Docker-SVR:

```bash
# Colab CLI wrapper is already installed and signed in.
~/.local/bin/colab-svr usage
~/.local/bin/colab-svr sessions

# Local CLI needs PyYAML (already present on this server).
python3 -c "import yaml, pathlib; print('ok')"

# Optional: put the helper on PATH for this shell.
export PATH="/home/james/docker/ubetra/colab-video/bin:$PATH"
# From a worktree or clone, use that checkout's colab-video/bin instead.
```

`ffprobe` and `ffmpeg` must be on the local PATH so the CLI can verify downloads. They already are on Docker-SVR.

Outputs default to `/home/james/video-jobs/ubetra/<YYYYMMDD>-<name>/`. Override with `UBV_OUTPUT_ROOT` or `--output-root`.

## Commands

From the `colab-video/` directory:

```bash
./bin/ubv status
./bin/ubv list
./bin/ubv estimate jobs/smoke-t2v-scenery.yaml
./bin/ubv build jobs/smoke-t2v-scenery.yaml -o /tmp/ubv-job.py
./bin/ubv run jobs/smoke-t2v-scenery.yaml
./bin/ubv verify /home/james/video-jobs/ubetra/<date>-smoke-t2v-scenery/scenery.mp4
```

`ubv run` does the following:

1. Reads the YAML spec and refuses blocked prompts or expensive GPUs.
2. Writes a self-contained Colab script with the job payload baked in.
3. Checks `colab-svr usage` and refuses to start if another session is already running.
4. Text-to-video with no local inputs: `colab-svr run --gpu <TYPE> --keep --timeout 0`.
5. Jobs with local inputs: `colab-svr new`, upload files, `colab-svr exec --timeout 0`. `run` can only ship the Python file, so inputs need a kept session.
6. Downloads the clip and remote `result.json`.
7. Writes `sidecar.json` (spec, seed, model, GPU, runtime, units) and `ffprobe.json`.
8. Extracts `frame.png`.
9. Stops the session, even after a failure, and checks that `colab-svr sessions` is empty.

`--timeout 0` is required. The Colab CLI default is 30 seconds without output, which is shorter than a weight download.

## Job spec

```yaml
name: smoke-t2v-scenery
type: text-to-video          # text-to-video | image-to-video | upscale | frame-interpolate | ffmpeg
model: ltx-video             # ltx-video | wan-2.2-ti2v-5b | realesrgan-x4plus | rife | ffmpeg
prompt: Slow aerial drift over a quiet alpine lake at dawn, no people
negative: people, person, face, text, watermark, blurry
seed: 42
resolution: 512x320          # width x height, divisible by 32 for generation
fps: 8
frames: 25                   # LTX-Video wants 8n+1
duration: 3.1                # used when frames is omitted
inputs:                      # local files; uploaded for I2V, upscale, interpolate, ffmpeg
  image: /path/to/still.png
  video: /path/to/clip.mp4
  audio: /path/to/track.wav
gpu: T4                      # T4 | L4 | CPU (ffmpeg only)
output: scenery.mp4
steps: 20
scale: 2                     # upscale factor
interpolate: 2               # RIFE multiplier
ffmpeg_args: []              # optional raw ffmpeg args after the -i inputs
```

Example specs live in [`jobs/`](jobs/).

## Backends

| Job | Model | GPU | Notes |
| --- | --- | --- | --- |
| text-to-video / image-to-video | `Lightricks/LTX-Video` (2B) | T4 | Default. About 10 GB VRAM with CPU offload. T4 uses float16. |
| text-to-video / image-to-video | `Wan-AI/Wan2.2-TI2V-5B-Diffusers` | L4 | Better quality, 24 GB class. Tight or failing on a stock Colab T4. |
| upscale | Real-ESRGAN `RealESRGAN_x4plus` | T4 | Vendored RRDBNet loads the official `.pth` on the VM. Frame-by-frame, then ffmpeg reassemble. Audio is copied when present. |
| frame-interpolate | Practical-RIFE | T4 | Clones the public RIFE repo onto the VM. |
| finish / concat / mux | ffmpeg | CPU | Re-encode, concat, or mux audio. No GPU units. |

VRAM and time, cold cache, rough:

- LTX-Video T2V, 512x320, 25 frames, T4 high-RAM: 15–30 minutes including the first weight download, well under 1 unit. A standard T4 VM has about 13 GB host RAM and can kill the kernel while the T5 encoder loads.
- Same job on a warm Drive cache: generation itself is a few minutes.
- Real-ESRGAN 2x of that clip, T4: about 5–15 minutes, mostly setup.
- Wan 2.2 TI2V-5B: use L4. A 480p short clip is often 20–40 minutes on a cold VM.

T4 on this Colab plan is about 1.19 units/hour. L4 is about 1.94 units/hour. `ubv estimate` uses those rates. Check `colab-svr usage` for the live balance.

## Weight caching

Each Colab VM starts empty. The remote script sets `HF_HOME` to `/content/ubetra-video/cache/hf`.

If Google Drive is already mounted at `/content/drive`, weights go to `/content/drive/MyDrive/ubetra-colab-video/` instead. `colab-svr drivemount` needs a person at the browser, so the unattended CLI does not mount Drive. After a manual mount, later jobs reuse that cache.

Do not copy those weights back to Docker-SVR. The server disk is nearly full.

## Cleanup

When a job finishes, fails, or you interrupt it:

```bash
~/.local/bin/colab-svr sessions
~/.local/bin/colab-svr usage
```

`ubv run` stops only the session it started. If that session is still listed:

```bash
~/.local/bin/colab-svr stop -s SESSION
```

Do not run `stop --all` while another job may be using the account. Leave no Colab runtime from this pipeline running.

## Later app integration

The running app already generates stills through `backend/app/services/image_gen.py` and the `/dynamics/{id}/images/generate` route. A later video hook should stay behind that same private, authenticated surface: write a YAML spec, call `ubv run`, and read the sidecar plus clip from `/home/james/video-jobs/ubetra/`. Do not expose Colab, the CLI, or the output folder on a public URL. This change does not wire that path.

## Smoke test

The smoke pair is scenery only, no people:

```bash
cd colab-video
./bin/ubv run jobs/smoke-t2v-scenery.yaml
# edit jobs/smoke-upscale.yaml so inputs.video points at the downloaded scenery.mp4
./bin/ubv run jobs/smoke-upscale.yaml
~/.local/bin/colab-svr sessions
```

Expect a 2–4 second low-res T4 clip, then a 2x upscale. Record units and wall time from the sidecar files.

LTX-Video on this account needs a high-RAM T4 (`high_mem: true`). A standard T4 VM has about 13 GB host RAM and can kill the kernel while T5 loads. Colab also needs `protobuf>=7` or the T5 tokenizer fails to load.

The first scenery T2V smoke succeeded on a high-RAM T4. The matching Real-ESRGAN upscale smoke is still pending until the Colab account is free.
