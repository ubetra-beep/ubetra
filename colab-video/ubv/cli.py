from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .builder import build_script
from .estimate import estimate_job
from .paths import DEFAULT_OUTPUT_ROOT, JOBS_DIR, WORK_DIR
from .runner import run_job, sessions_idle, sessions_text, usage_snapshot
from .spec import SpecError, load_spec
from .verify import verify_video


def _print_estimate(spec, estimate) -> None:
    print(f"job:      {spec.name}")
    print(f"type:     {spec.type}")
    print(f"model:    {spec.model} ({spec.hf_model})")
    print(f"gpu:      {spec.gpu}")
    print(f"seed:     {spec.seed}")
    print(f"frames:   {spec.resolved_frames()}")
    print(f"minutes:  {estimate.minutes} (estimate, cold cache)")
    print(f"units:    {estimate.units}  @ {estimate.units_per_hour}/hr")
    for note in estimate.notes:
        print(f"note:     {note}")


def cmd_estimate(args: argparse.Namespace) -> int:
    spec = load_spec(args.spec, allow_expensive_gpu=args.allow_a100)
    _print_estimate(spec, estimate_job(spec))
    usage_snapshot()
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    print("example specs:")
    if JOBS_DIR.is_dir():
        for path in sorted(JOBS_DIR.glob("*.yaml")):
            print(f"  {path}")
    root = Path(args.output_root)
    print(f"completed jobs under {root}:")
    if not root.is_dir():
        print("  (none yet)")
        return 0
    found = False
    for path in sorted(root.iterdir()):
        if not path.is_dir():
            continue
        sidecar = path / "sidecar.json"
        found = True
        if sidecar.is_file():
            data = json.loads(sidecar.read_text(encoding="utf-8"))
            status = "ok" if data.get("ok") else "incomplete"
            summary = data.get("ffprobe") or {}
            print(
                f"  {path.name}  {status}  "
                f"{summary.get('width')}x{summary.get('height')}  "
                f"{summary.get('duration')}s  units={data.get('units_spent')}"
            )
        else:
            print(f"  {path.name}")
    if not found:
        print("  (none yet)")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    spec = load_spec(args.spec, allow_expensive_gpu=args.allow_a100)
    dest = Path(args.output) if args.output else (WORK_DIR / f"{spec.name}.py")
    build_script(spec, dest)
    print(dest)
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    spec = load_spec(args.spec, allow_expensive_gpu=args.allow_a100)
    result = run_job(
        spec,
        output_root=Path(args.output_root),
        keep_session=args.keep_session,
        dry_run=args.dry_run,
    )
    print(json.dumps({k: result[k] for k in result if k != "remote"}, indent=2))
    if not args.dry_run and not args.keep_session:
        if not sessions_idle():
            print("Colab sessions are still running; stop them before leaving.", file=sys.stderr)
            return 2
    return 0 if result.get("ok") or result.get("dry_run") else 1


def cmd_verify(args: argparse.Namespace) -> int:
    summary = verify_video(Path(args.video))
    print(json.dumps(summary["summary"], indent=2))
    return 0


def cmd_status(_args: argparse.Namespace) -> int:
    usage_snapshot()
    sessions_text()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ubv",
        description="UBETRA private Colab video jobs. Outputs stay on this machine.",
    )
    parser.add_argument(
        "--allow-a100",
        action="store_true",
        help="Allow A100/H100/G4. Use only when James asked for that GPU.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Build, run on Colab, download, verify")
    p_run.add_argument("spec")
    p_run.add_argument("--output-root", default=str(DEFAULT_OUTPUT_ROOT))
    p_run.add_argument("--dry-run", action="store_true")
    p_run.add_argument("--keep-session", action="store_true")
    p_run.set_defaults(func=cmd_run)

    p_est = sub.add_parser("estimate", help="Estimate runtime and compute units")
    p_est.add_argument("spec")
    p_est.set_defaults(func=cmd_estimate)

    p_list = sub.add_parser("list", help="List example specs and completed jobs")
    p_list.add_argument("--output-root", default=str(DEFAULT_OUTPUT_ROOT))
    p_list.set_defaults(func=cmd_list)

    p_build = sub.add_parser("build", help="Write the self-contained Colab script")
    p_build.add_argument("spec")
    p_build.add_argument("-o", "--output")
    p_build.set_defaults(func=cmd_build)

    p_ver = sub.add_parser("verify", help="ffprobe a local video")
    p_ver.add_argument("video")
    p_ver.set_defaults(func=cmd_verify)

    p_status = sub.add_parser("status", help="Show Colab balance and sessions")
    p_status.set_defaults(func=cmd_status)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except SpecError as exc:
        print(f"spec error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001
        print(f"error: {exc}", file=sys.stderr)
        return 1
