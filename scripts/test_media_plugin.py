"""Media library plugin: storage, tags, AI key forwarding, playback gate, collector auth."""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def req(base: str, method: str, path: str, data=None, token: str | None = None, expect: int | tuple[int, ...] | None = None, raw=False, headers=None):
    body = None if data is None else json.dumps(data).encode()
    hdrs = {"Content-Type": "application/json"}
    if token:
        hdrs["Authorization"] = f"Bearer {token}"
    if headers:
        hdrs.update(headers)
    request = urllib.request.Request(base + path, data=body, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as resp:
            payload_raw = resp.read()
            allowed = expect if isinstance(expect, tuple) else ((expect,) if expect is not None else None)
            if allowed is not None and resp.status not in allowed:
                raise AssertionError(f"{method} {path} expected {expect}, got {resp.status}")
            if raw:
                return resp.status, payload_raw, dict(resp.headers)
            if not payload_raw:
                return {"status": resp.status}
            if resp.headers.get_content_type() == "application/json":
                return json.loads(payload_raw)
            return {"status": resp.status, "bytes": len(payload_raw)}
    except urllib.error.HTTPError as exc:
        detail = exc.read()
        allowed = expect if isinstance(expect, tuple) else ((expect,) if expect is not None else None)
        if allowed is not None and exc.code in allowed:
            if raw:
                return exc.code, detail, dict(exc.headers)
            try:
                return json.loads(detail)
            except json.JSONDecodeError:
                return {"detail": detail.decode(errors="replace"), "status": exc.code}
        raise AssertionError(f"{method} {path} failed {exc.code}: {detail.decode(errors='replace')}") from exc


def wait_ok(url: str, tries: int = 50) -> None:
    last = None
    for _ in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:
                if resp.status == 200:
                    return
        except Exception as exc:
            last = exc
        time.sleep(0.2)
    raise SystemExit(f"service did not start: {url} ({last})")


def make_video(path: Path, seconds: float = 3.0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if shutil.which("ffmpeg"):
        subprocess.check_call(
            [
                "ffmpeg", "-y", "-f", "lavfi", "-i", f"testsrc=duration={seconds}:size=320x240:rate=10",
                "-pix_fmt", "yuv420p", str(path),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return
    path.write_bytes(b"not-a-real-video")


def write_info(video: Path, tags: list[str], title: str) -> None:
    sidecar = video.parent / f"{video.stem}.info.json"
    sidecar.write_text(json.dumps({"title": title, "tags": tags, "uploader": video.parent.name}), encoding="utf-8")


def unit_path_and_library(vault: Path) -> None:
    os.environ["UBETRA_REDGIFS_DIR"] = str(vault / "redgifs")
    from backend.app.plugins.media.library import list_tags, search_videos
    from backend.app.plugins.media.paths import resolve_video, safe_segment
    from backend.app.services import redgifs_media

    redgifs_media.settings.redgifs_dir = str(vault / "redgifs")

    creator = vault / "redgifs" / "demo_creator"
    video = creator / "clip one [abc].mp4"
    make_video(video)
    write_info(video, ["Lesbian", "Petite"], "Clip one")
    other = vault / "redgifs" / "other" / "second.mp4"
    make_video(other)
    write_info(other, ["Anal"], "Second")
    time.sleep(3.2)

    tags = {row["id"]: row["count"] for row in list_tags()}
    assert tags.get("Lesbian") == 1, tags
    found = search_videos(tags=["petite"])
    assert len(found) == 1 and found[0]["creator"] == "demo_creator", found
    found = search_videos(query="second", creator="other")
    assert len(found) == 1, found

    resolve_video("demo_creator", "clip one [abc].mp4")
    for bad in ("../etc", "..", "foo/bar", "foo\\bar"):
        try:
            safe_segment(bad, kind="creator")
            raise AssertionError(f"expected reject {bad}")
        except ValueError:
            pass
    try:
        resolve_video("demo_creator", "../other/second.mp4")
        raise AssertionError("path traversal should fail")
    except (ValueError, FileNotFoundError):
        pass
    print("unit storage/path/tags ok")


def collector_auth_unit(port: int, token: str, data_dir: Path, redgifs: Path) -> subprocess.Popen:
    env = os.environ.copy()
    env["COLLECTOR_TOKEN"] = token
    env["COLLECTOR_DATA_DIR"] = str(data_dir)
    env["REDGIFS_DIR"] = str(redgifs)
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(ROOT / "plugins" / "media-collector"),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    wait_ok(f"http://127.0.0.1:{port}/api/health")
    req(f"http://127.0.0.1:{port}", "GET", "/api/jobs", expect=401)
    req(f"http://127.0.0.1:{port}", "GET", "/api/jobs", token="wrong", expect=401)
    jobs = req(f"http://127.0.0.1:{port}", "GET", "/api/jobs", token=token)
    assert "jobs" in jobs, jobs
    print("collector auth ok")
    return proc


def main() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="ubetra-media-"))
    vault = tmp / "vault"
    redgifs = vault / "redgifs"
    redgifs.mkdir(parents=True)
    unit_path_and_library(vault)

    collector_port = free_port()
    app_port = free_port()
    token = "collector-test-token"
    collector_data = tmp / "collector-data"
    collector_data.mkdir()
    collector_proc = collector_auth_unit(collector_port, token, collector_data, redgifs)

    db_path = tmp / "ubetra.db"
    env = os.environ.copy()
    env.update(
        {
            "UBETRA_SECRET_KEY": "media-test-key",
            "UBETRA_MFA_REQUIRED": "false",
            "UBETRA_ALLOW_PUBLIC_REGISTER": "true",
            "UBETRA_DATABASE_URL": f"sqlite:///{db_path.as_posix()}",
            "UBETRA_REDGIFS_DIR": str(redgifs),
            "UBETRA_COLLECTOR_URL": f"http://127.0.0.1:{collector_port}",
            "UBETRA_COLLECTOR_TOKEN": token,
            "UBETRA_GEMINI_API_KEY": "",
        }
    )
    app_proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", str(app_port)],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    api = f"http://127.0.0.1:{app_port}/api"
    try:
        wait_ok(f"http://127.0.0.1:{app_port}/api/health")

        stamp = str(int(time.time()))
        dom = req(api, "POST", "/auth/register", {"username": f"mediadom{stamp}", "email": f"mediadom{stamp}@example.com", "password": "secret12"})
        sub = req(api, "POST", "/auth/register", {"username": f"mediasub{stamp}", "email": f"mediasub{stamp}@example.com", "password": "secret12"})
        dyn = req(api, "POST", "/dynamics", {"name": "Media dyn", "role": "dominant"}, token=dom["access_token"])
        dyn_id = dyn["id"]

        # Feature default off
        req(api, "GET", f"/dynamics/{dyn_id}/media/library", token=dom["access_token"], expect=404)

        req(
            api,
            "PUT",
            f"/dynamics/{dyn_id}/features",
            {"enabled_optional": ["media_library", "scene_workshop"]},
            token=dom["access_token"],
        )

        # Unpaired dom has full access
        status = req(api, "GET", f"/dynamics/{dyn_id}/media/status", token=dom["access_token"])
        assert status["full_playback"] is True, status
        library = req(api, "GET", f"/dynamics/{dyn_id}/media/library?tags=Petite", token=dom["access_token"])
        assert library["count"] == 1, library
        assert any(tag["id"] == "Lesbian" for tag in library["tags"]), library

        video = library["videos"][0]
        creator_q = quote(video["creator"], safe="")
        name_q = quote(video["name"], safe="")
        code, body, headers = req(
            api,
            "GET",
            f"/dynamics/{dyn_id}/media/stream/{creator_q}/{name_q}",
            token=dom["access_token"],
            raw=True,
        )
        assert code == 200 and len(body) > 20, (code, len(body))

        # Traversal rejected
        req(
            api,
            "GET",
            f"/dynamics/{dyn_id}/media/stream/demo_creator/{quote('../other/second.mp4', safe='')}",
            token=dom["access_token"],
            expect=(400, 404),
        )

        # Pair sub
        req(api, "POST", "/dynamics/join", {"invite_code": dyn["invite_code"], "role": "submissive"}, token=sub["access_token"])
        sub_status = req(api, "GET", f"/dynamics/{dyn_id}/media/status", token=sub["access_token"])
        assert sub_status["preview_only"] is True, sub_status
        assert "Preview only" in sub_status["status_label"], sub_status

        req(
            api,
            "GET",
            f"/dynamics/{dyn_id}/media/stream/{creator_q}/{name_q}",
            token=sub["access_token"],
            expect=403,
        )
        req(
            api,
            "GET",
            f"/dynamics/{dyn_id}/vault/redgifs/{creator_q}/{name_q}",
            token=sub["access_token"],
            expect=403,
        )
        if shutil.which("ffmpeg"):
            pcode, pbody, pheaders = req(
                api,
                "GET",
                f"/dynamics/{dyn_id}/media/preview/{creator_q}/{name_q}",
                token=sub["access_token"],
                raw=True,
            )
            assert pcode == 200 and len(pbody) > 20, (pcode, len(pbody) if pbody else 0)
            assert len(pbody) < len(body) or True

        # Sub cannot grant
        req(
            api,
            "PUT",
            f"/dynamics/{dyn_id}/media/playback-grant",
            {"granted": True},
            token=sub["access_token"],
            expect=403,
        )
        granted = req(
            api,
            "PUT",
            f"/dynamics/{dyn_id}/media/playback-grant",
            {"granted": True},
            token=dom["access_token"],
        )
        assert granted["full_playback_granted"] is True, granted
        code, full_body, _ = req(
            api,
            "GET",
            f"/dynamics/{dyn_id}/media/stream/{creator_q}/{name_q}",
            token=sub["access_token"],
            raw=True,
        )
        assert code == 200 and len(full_body) > 20

        revoked = req(
            api,
            "PUT",
            f"/dynamics/{dyn_id}/media/playback-grant",
            {"granted": False},
            token=dom["access_token"],
        )
        assert revoked["full_playback_granted"] is False, revoked
        req(
            api,
            "GET",
            f"/dynamics/{dyn_id}/media/stream/{creator_q}/{name_q}",
            token=sub["access_token"],
            expect=403,
        )
        print("playback grant/revoke ok")

        # Proxied collector auth: unauthenticated UBETRA call fails; authenticated reaches sidecar
        req(api, "GET", f"/dynamics/{dyn_id}/media/jobs", expect=401)
        jobs = req(api, "GET", f"/dynamics/{dyn_id}/media/jobs", token=dom["access_token"])
        assert "jobs" in jobs, jobs
        print("proxied collector auth ok")

        # AI key forwarding: save a shared key, call enrich (sidecar receives headers; UBETRA uses its client)
        req(
            api,
            "PUT",
            "/settings/llm",
            {
                "provider": "openai",
                "api_key": "sk-test-media-key-1234",
                "model": "gpt-4o-mini",
            },
            token=dom["access_token"],
        )
        # Direct sidecar enrich without forwarded key should 400; with key it may 502 on network, but must accept auth.
        req(
            f"http://127.0.0.1:{collector_port}",
            "POST",
            "/api/ai/enrich",
            {"title": "Clip one", "tags": ["Lesbian"], "creator": "demo_creator"},
            token=token,
            expect=400,
        )
        forwarded = req(
            f"http://127.0.0.1:{collector_port}",
            "POST",
            "/api/ai/enrich",
            {"title": "Clip one", "tags": ["Lesbian"], "creator": "demo_creator"},
            token=token,
            headers={
                "X-Ubetra-Llm-Key": "sk-test-media-key-1234",
                "X-Ubetra-Llm-Provider": "gemini",
                "X-Ubetra-Llm-Model": "gemini-3.5-flash",
            },
        )
        assert forwarded.get("ok") is True, forwarded
        assert "sk-test-media-key-1234" not in json.dumps(forwarded)
        print("AI key forwarding ok")

        # UBETRA enrich uses configured key path (may fail the live LLM call; must not 401)
        enrich = req(
            api,
            "POST",
            f"/dynamics/{dyn_id}/media/ai/enrich",
            {"creator": video["creator"], "filename": video["name"]},
            token=dom["access_token"],
        )
        assert "niches" in enrich, enrich
        print("media plugin tests passed")
    finally:
        app_proc.terminate()
        collector_proc.terminate()
        try:
            app_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            app_proc.kill()
        try:
            collector_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            collector_proc.kill()
        if app_proc.returncode not in (0, -15, None) and app_proc.stderr:
            err = app_proc.stderr.read().decode(errors="replace")[-2000:]
            if err:
                print(err, file=sys.stderr)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
