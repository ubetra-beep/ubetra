from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path

from .builder import build_script
from .estimate import estimate_job
from .paths import COLAB_SVR, DEFAULT_OUTPUT_ROOT, REMOTE_ROOT, WORK_DIR
from .spec import JobSpec
from .verify import extract_frame, verify_video


class RunnerError(RuntimeError):
    pass


def _colab_bin() -> str:
    path = Path(COLAB_SVR)
    if not path.is_file():
        raise RunnerError(f"colab-svr wrapper not found at {path}")
    return str(path)


def colab(args: list[str], *, timeout: float | None = None, check: bool = True) -> subprocess.CompletedProcess:
    cmd = [_colab_bin(), *args]
    print("[ubv] " + " ".join(cmd), flush=True)
    return subprocess.run(
        cmd,
        check=check,
        text=True,
        capture_output=False,
        timeout=timeout,
    )


def colab_exec(session: str, script: Path, *, timeout: str = "0", attempts: int = 3) -> None:
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            colab(["exec", "-s", session, "-f", str(script), "--timeout", timeout])
            return
        except subprocess.CalledProcessError as exc:
            last_error = exc
            status = colab_capture(["status", "-s", session], check=False)
            text = (status.stdout or "") + (status.stderr or "")
            print(text, end="" if text.endswith("\n") else "\n", flush=True)
            if "IDLE" in text and attempt < attempts:
                print(
                    f"[ubv] exec lost the Colab connection; retrying ({attempt}/{attempts})",
                    flush=True,
                )
                time.sleep(5)
                continue
            raise
    raise RunnerError(f"colab-svr exec failed after {attempts} attempts") from last_error


def colab_retry(args: list[str], *, attempts: int = 4, delay: float = 20.0) -> None:
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            colab(args)
            return
        except subprocess.CalledProcessError as exc:
            last_error = exc
            print(
                f"[ubv] colab-svr failed (attempt {attempt}/{attempts}): exit {exc.returncode}",
                flush=True,
            )
            leftover = sessions_text()
            if "no active sessions" not in leftover.lower():
                raise RunnerError(
                    "Colab command failed and a session is still listed. "
                    "This CLI will not stop a session it did not start:\n" + leftover
                ) from exc
            if attempt < attempts:
                print(f"[ubv] waiting {delay:.0f}s before retry", flush=True)
                time.sleep(delay)
    raise RunnerError(f"colab-svr failed after {attempts} attempts: {args}") from last_error


def colab_capture(args: list[str], *, check: bool = True) -> subprocess.CompletedProcess:
    cmd = [_colab_bin(), *args]
    print("[ubv] " + " ".join(cmd), flush=True)
    return subprocess.run(cmd, check=check, text=True, capture_output=True)


def parse_balance(text: str) -> float | None:
    match = re.search(r"Current balance:\s*([0-9.]+)", text)
    if match:
        return float(match.group(1))
    match = re.search(r"([0-9.]+)\s+compute units", text)
    if match:
        return float(match.group(1))
    return None


def usage_snapshot() -> dict:
    proc = colab_capture(["usage"], check=False)
    text = (proc.stdout or "") + (proc.stderr or "")
    print(text, end="" if text.endswith("\n") else "\n", flush=True)
    return {"raw": text, "balance": parse_balance(text), "ok": proc.returncode == 0}


def sessions_text() -> str:
    proc = colab_capture(["sessions"], check=False)
    text = (proc.stdout or "") + (proc.stderr or "")
    print(text, end="" if text.endswith("\n") else "\n", flush=True)
    return text


def sessions_idle(text: str | None = None) -> bool:
    blob = sessions_text() if text is None else text
    lowered = blob.lower()
    if "no active sessions" in lowered:
        return True
    # Any listed session name means something is still allocated.
    lines = [ln.strip() for ln in blob.splitlines() if ln.strip()]
    interesting = [
        ln
        for ln in lines
        if not ln.lower().startswith("[colab]")
        and "session" not in ln.lower()
        and "usage" not in ln.lower()
    ]
    return len(interesting) == 0 and "no active" in lowered


def stop_session(name: str) -> None:
    colab(["stop", "-s", name], check=False)


def stop_all_if_ours(name: str) -> None:
    stop_session(name)
    text = sessions_text()
    if name in text and "no active sessions" not in text.lower():
        colab(["stop", "-s", name], check=False)


def job_output_dir(spec: JobSpec, output_root: Path | None = None) -> Path:
    root = Path(output_root or DEFAULT_OUTPUT_ROOT)
    stamp = datetime.now().strftime("%Y%m%d")
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", spec.name).strip("-") or "job"
    path = root / f"{stamp}-{safe}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _session_name(spec: JobSpec) -> str:
    safe = re.sub(r"[^A-Za-z0-9]+", "", spec.name)[:18] or "job"
    return f"ubv{safe}{int(time.time()) % 100000}"


def _gpu_args(spec: JobSpec) -> list[str]:
    args: list[str] = []
    if spec.gpu != "CPU":
        args.extend(["--gpu", spec.gpu])
    # Standard Colab T4 VMs have ~13 GB host RAM. LTX-Video plus T5 needs more.
    if spec.high_mem and spec.gpu == "T4":
        args.append("--high-mem")
    return args


def _upload_inputs(session: str, spec: JobSpec) -> None:
    mkdir_script = WORK_DIR / f"{session}-mkdir.py"
    mkdir_script.write_text(
        "from pathlib import Path\n"
        f"Path('{REMOTE_ROOT}/inputs').mkdir(parents=True, exist_ok=True)\n"
        f"Path('{REMOTE_ROOT}/outputs').mkdir(parents=True, exist_ok=True)\n"
        "print('dirs ready')\n",
        encoding="utf-8",
    )
    colab_exec(session, mkdir_script, timeout="60")
    for role, local in spec.inputs.items():
        src = Path(local).expanduser().resolve()
        if not src.is_file():
            raise RunnerError(f"input {role} not found: {src}")
        remote = f"{REMOTE_ROOT}/inputs/{src.name}"
        colab(["upload", "-s", session, str(src), remote])


def _download_outputs(session: str, spec: JobSpec, dest_dir: Path) -> tuple[Path, Path]:
    video = dest_dir / spec.output
    result = dest_dir / "remote-result.json"
    colab(
        [
            "download",
            "-s",
            session,
            f"{REMOTE_ROOT}/outputs/{spec.output}",
            str(video),
        ]
    )
    colab(
        [
            "download",
            "-s",
            session,
            f"{REMOTE_ROOT}/outputs/result.json",
            str(result),
        ],
        check=False,
    )
    return video, result


def run_job(
    spec: JobSpec,
    *,
    output_root: Path | None = None,
    keep_session: bool = False,
    dry_run: bool = False,
) -> dict:
    started = time.time()
    dest_dir = job_output_dir(spec, output_root)
    if dry_run:
        dest_dir = dest_dir / "dry-run"
        dest_dir.mkdir(parents=True, exist_ok=True)
    work = WORK_DIR / dest_dir.name
    work.mkdir(parents=True, exist_ok=True)
    script_path = work / "job.py"
    build_script(spec, script_path)
    shutil.copy2(spec.source_path, dest_dir / "spec.yaml") if spec.source_path else None
    shutil.copy2(script_path, dest_dir / "job.py")

    estimate = estimate_job(spec)
    before = usage_snapshot()
    session = _session_name(spec)
    used_interactive = bool(spec.inputs)

    sidecar = {
        "name": spec.name,
        "spec": spec.to_dict(),
        "seed": spec.seed,
        "model": spec.model,
        "hf_model": spec.hf_model,
        "gpu": spec.gpu,
        "session": session,
        "estimate": {
            "minutes": estimate.minutes,
            "units": estimate.units,
            "units_per_hour": estimate.units_per_hour,
            "notes": estimate.notes,
        },
        "units_before": before.get("balance"),
        "output_dir": str(dest_dir),
        "started_at": datetime.now().isoformat(timespec="seconds"),
        "mode": "new-upload-exec" if used_interactive else "run-keep",
    }

    if dry_run:
        sidecar["dry_run"] = True
        sidecar["script"] = str(script_path)
        (dest_dir / "sidecar.json").write_text(json.dumps(sidecar, indent=2) + "\n", encoding="utf-8")
        return sidecar

    if before.get("balance") is not None and before["balance"] < max(1.0, estimate.units):
        raise RunnerError(
            f"Colab balance {before['balance']} is below the estimated {estimate.units} units"
        )

    existing = sessions_text()
    if "no active sessions" not in existing.lower():
        raise RunnerError(
            "A Colab session is already running. This account allows one session. "
            "Wait until it is gone; do not stop a session this job did not start:\n"
            + existing
        )

    gpu_flag = _gpu_args(spec)
    try:
        if used_interactive:
            colab_retry(["new", "-s", session, *gpu_flag])
            _upload_inputs(session, spec)
            colab_exec(session, script_path, timeout="0")
        else:
            # --keep so outputs can be downloaded; the VM is stopped in finally.
            colab_retry(
                [
                    "run",
                    *gpu_flag,
                    "--keep",
                    "--timeout",
                    "0",
                    "-s",
                    session,
                    str(script_path),
                ]
            )
        try:
            video, remote_result = _download_outputs(session, spec, dest_dir)
        except subprocess.CalledProcessError:
            # Keep the remote traceback if the job wrote result.json before dying.
            colab(
                [
                    "download",
                    "-s",
                    session,
                    f"{REMOTE_ROOT}/outputs/result.json",
                    str(dest_dir / "remote-result.json"),
                ],
                check=False,
            )
            raise
        verified = verify_video(video)
        frame_path = dest_dir / "frame.png"
        try:
            extract_frame(video, frame_path)
        except Exception as exc:  # noqa: BLE001
            print(f"[ubv] frame extract skipped: {exc}", flush=True)
            frame_path = None
        remote_payload = {}
        if remote_result.is_file():
            remote_payload = json.loads(remote_result.read_text(encoding="utf-8"))
            if remote_payload.get("ok") is False:
                raise RunnerError(f"remote job failed: {remote_payload.get('error')}")
        elapsed = round(time.time() - started, 2)
        sidecar.update(
            {
                "ok": True,
                "runtime_seconds": elapsed,
                "output": str(video),
                "frame": None if frame_path is None else str(frame_path),
                "ffprobe": verified["summary"],
                "remote": remote_payload,
                "finished_at": datetime.now().isoformat(timespec="seconds"),
            }
        )
        (dest_dir / "ffprobe.json").write_text(
            json.dumps(verified["probe"], indent=2) + "\n", encoding="utf-8"
        )
        (dest_dir / "sidecar.json").write_text(json.dumps(sidecar, indent=2) + "\n", encoding="utf-8")
        return sidecar
    except Exception:
        sidecar["ok"] = False
        sidecar["runtime_seconds"] = round(time.time() - started, 2)
        colab(
            [
                "download",
                "-s",
                session,
                f"{REMOTE_ROOT}/outputs/result.json",
                str(dest_dir / "remote-result.json"),
            ],
            check=False,
        )
        (dest_dir / "sidecar.json").write_text(json.dumps(sidecar, indent=2) + "\n", encoding="utf-8")
        raise
    finally:
        if not keep_session and not dry_run:
            stop_all_if_ours(session)
            leftover = sessions_text()
            if "no active sessions" not in leftover.lower():
                print("[ubv] WARNING: a Colab session is still listed after stop", flush=True)
            after = usage_snapshot()
            sidecar["units_after"] = after.get("balance")
            if before.get("balance") is not None and after.get("balance") is not None:
                sidecar["units_spent"] = round(before["balance"] - after["balance"], 3)
            sidecar_path = dest_dir / "sidecar.json"
            if sidecar_path.is_file() or sidecar.get("ok") is not None:
                sidecar_path.write_text(json.dumps(sidecar, indent=2) + "\n", encoding="utf-8")
