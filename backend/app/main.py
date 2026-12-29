from pathlib import Path
from urllib.parse import urlsplit
import json
import os
import re

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from .catalog import ensure_data_dir, seed_catalog
from .config import ROOT_DIR, settings
from .services.app_updates import updates_payload
from .services.vapid import ensure_vapid_keys
from .database import Base, SessionLocal, engine
from .migrate import run_migrations
from .routers import (
    account,
    acts,
    assistant,
    auth,
    chastity,
    check_in,
    context_links,
    core_knowledge,
    dynamics,
    feelings,
    gear,
    google_tasks,
    interests,
    interview,
    journals,
    kiosk,
    image_gen,
    play_games,
    instructor,
    onboarding,
    org_tracking,
    history_dashboard,
    agreements,
    censor,
    chat,
    push,
    punishments,
    settings as settings_router,
    sleep,
    switch,
    cycle,
    tasks,
    vault,
    video,
    watch,
)

HAR_CATALOG = Path(
    r"C:\Users\james\Documents\artebu-source\api.artebu.com\dynamic\sex_interests!dynamic_token=dynamic_QVgVAZ5NjWtB"
)

FRONTEND_DIR = ROOT_DIR / "frontend"
ICON_STYLES = ("violet", "sage", "midnight", "ember", "cream")
DEFAULT_ICON_STYLE = "violet"

app = FastAPI(title="UBETRA", version="0.75")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins + ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(account.router, prefix="/api")
app.include_router(dynamics.router, prefix="/api")
app.include_router(interests.router, prefix="/api")
app.include_router(core_knowledge.router, prefix="/api")
app.include_router(assistant.router, prefix="/api")
app.include_router(interview.router, prefix="/api")
app.include_router(onboarding.router, prefix="/api")
app.include_router(context_links.router, prefix="/api")
app.include_router(journals.router, prefix="/api")
app.include_router(org_tracking.router, prefix="/api")
app.include_router(feelings.router, prefix="/api")
app.include_router(punishments.router, prefix="/api")
app.include_router(history_dashboard.router, prefix="/api")
app.include_router(chastity.router, prefix="/api")
app.include_router(agreements.router, prefix="/api")
app.include_router(check_in.router, prefix="/api")
app.include_router(acts.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(gear.router, prefix="/api")
app.include_router(vault.router, prefix="/api")
app.include_router(google_tasks.router, prefix="/api")
app.include_router(sleep.router, prefix="/api")
app.include_router(switch.router, prefix="/api")
app.include_router(sleep.callback_router, prefix="/api")
app.include_router(cycle.router, prefix="/api")
app.include_router(kiosk.router, prefix="/api")
app.include_router(instructor.router, prefix="/api")
app.include_router(image_gen.router, prefix="/api")
app.include_router(play_games.router, prefix="/api")
app.include_router(push.router, prefix="/api")
app.include_router(settings_router.router, prefix="/api")
app.include_router(tasks.router, prefix="/api")
app.include_router(video.router, prefix="/api")
app.include_router(watch.router, prefix="/api")
app.include_router(watch.summary_router, prefix="/api")
app.include_router(censor.router, prefix="/api")


@app.on_event("startup")
def on_startup() -> None:
    ensure_data_dir()
    ensure_vapid_keys()
    Base.metadata.create_all(bind=engine)
    run_migrations()
    db = SessionLocal()
    try:
        seed_catalog(db, har_fallback=HAR_CATALOG if HAR_CATALOG.exists() else None)
        from .services.feelings import seed_feeling_emotions

        seed_feeling_emotions(db)
        db.commit()
    finally:
        db.close()
    from .services.task_notify import start_task_notify_loop
    from .services.relationship_check_in import start_check_in_loop

    start_task_notify_loop()
    start_check_in_loop()


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/privacy")
def privacy_policy() -> HTMLResponse:
    page = FRONTEND_DIR / "privacy.html"
    if page.is_file():
        return HTMLResponse(page.read_text(encoding="utf-8"), headers={"Cache-Control": "no-cache"})
    return HTMLResponse("<h1>Privacy</h1><p>Host a privacy policy on this self-hosted UBETRA.</p>")


APK_DIST = ROOT_DIR / "mobile" / "dist"


USERSCRIPT_DIR = ROOT_DIR / "userscripts"
USERSCRIPT_PLACEHOLDER = "http://YOUR_SERVER:18000"
USERSCRIPT_PATH = "/userscripts/ubetra-censor.user.js"


def _clean_base_url(value: str) -> str | None:
    """Return a normalized http(s) base URL that is safe to embed in the userscript."""
    try:
        parts = urlsplit(value.strip().rstrip("/"))
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    if parts.query or parts.fragment:
        return None
    host = parts.netloc
    host_only = host
    if host.startswith("["):
        close = host.find("]")
        if close < 0:
            return None
        host_only = host[1:close]
        rest = host[close + 1:]
        if not all(c in "0123456789abcdefABCDEF:." for c in host_only):
            return None
    else:
        host_only, sep, port = host.partition(":")
        rest = sep + port
        if not re.fullmatch(r"[A-Za-z0-9.-]+", host_only):
            return None
    if rest and not re.fullmatch(r":[0-9]{1,5}", rest):
        return None
    if not re.fullmatch(r"(?:/[A-Za-z0-9._~-]+)*", parts.path):
        return None
    return f"{parts.scheme}://{parts.netloc}{parts.path}"


def _userscript_base_url(request: Request) -> str:
    configured = os.environ.get("UBETRA_PUBLIC_URL", "").strip()
    if configured:
        base = _clean_base_url(configured)
        if base is None:
            raise HTTPException(status_code=500, detail="UBETRA_PUBLIC_URL is not a valid http(s) URL")
        return base

    def first(header: str) -> str:
        return request.headers.get(header, "").split(",")[0].strip()

    scheme = first("x-forwarded-proto") or request.url.scheme
    host = first("x-forwarded-host") or request.url.netloc
    base = _clean_base_url(f"{scheme.lower()}://{host}")
    if base is None:
        raise HTTPException(status_code=400, detail="Invalid host for userscript URL")
    return base


@app.get("/api/censor/browser-install")
def browser_censor_install(request: Request) -> JSONResponse:
    """Install link for the browser censor, using the same base URL as the served script."""
    base = _userscript_base_url(request)
    return JSONResponse(
        {"base_url": base, "install_url": base + USERSCRIPT_PATH},
        headers={"Cache-Control": "no-store"},
    )


@app.api_route(USERSCRIPT_PATH, methods=["GET", "HEAD"])
def browser_censor_userscript(request: Request) -> Response:
    """Tampermonkey install URL for the Edge browser censor."""
    path = USERSCRIPT_DIR / "ubetra-censor.user.js"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Userscript not published")
    body = path.read_text(encoding="utf-8").replace(USERSCRIPT_PLACEHOLDER, _userscript_base_url(request))
    content = body.encode("utf-8")
    return Response(
        content=b"" if request.method == "HEAD" else content,
        media_type="text/javascript; charset=utf-8",
        headers={
            "Cache-Control": "no-cache",
            "Content-Length": str(len(content)),
            "Vary": "Host, X-Forwarded-Host, X-Forwarded-Proto",
        },
    )


def _published_apk() -> Path | None:
    for name in ("ubetra.apk", "ubetra-debug.apk"):
        path = APK_DIST / name
        if path.is_file() and path.stat().st_size > 0:
            return path
    return None


@app.get("/api/app/updates")
def app_updates() -> dict:
    payload = updates_payload()
    payload["android"] = android_apk_status()
    return payload


@app.get("/api/app/android")
def android_apk_status() -> dict:
    apk = _published_apk()
    meta: dict = {}
    meta_path = APK_DIST / "ubetra.json"
    if meta_path.is_file():
        try:
            loaded = json.loads(meta_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                meta = loaded
        except json.JSONDecodeError:
            meta = {}
    if apk is None:
        return {
            "available": False,
            "version": meta.get("version") or "",
            "version_code": int(meta.get("version_code") or 0),
            "built_at": meta.get("built_at") or "",
            "size": 0,
            "url": "/apk/ubetra.apk",
        }
    return {
        "available": True,
        "version": str(meta.get("version") or "debug"),
        "version_code": int(meta.get("version_code") or 0),
        "built_at": str(meta.get("built_at") or ""),
        "size": apk.stat().st_size,
        "url": "/apk/ubetra.apk",
    }


@app.api_route("/apk/ubetra.apk", methods=["GET", "HEAD"])
def download_android_apk(request: Request) -> Response:
    apk = _published_apk()
    if apk is None:
        raise HTTPException(status_code=404, detail="Android APK is not published on this server.")
    headers = {
        "Cache-Control": "no-cache",
        "Accept-Ranges": "bytes",
        "Content-Length": str(apk.stat().st_size),
        "Content-Disposition": 'attachment; filename="ubetra.apk"',
    }
    if request.method == "HEAD":
        return Response(status_code=200, media_type="application/vnd.android.package-archive", headers=headers)
    return FileResponse(
        apk,
        media_type="application/vnd.android.package-archive",
        filename="ubetra.apk",
        headers={"Cache-Control": "no-cache"},
    )


def _published_wear_apk() -> Path | None:
    path = APK_DIST / "ubetra-wear.apk"
    if path.is_file() and path.stat().st_size > 0:
        return path
    return None


@app.api_route("/apk/ubetra-wear.apk", methods=["GET", "HEAD"])
def download_wear_apk(request: Request) -> Response:
    apk = _published_wear_apk()
    if apk is None:
        raise HTTPException(status_code=404, detail="Wear APK is not published on this server.")
    headers = {
        "Cache-Control": "no-cache",
        "Accept-Ranges": "bytes",
        "Content-Length": str(apk.stat().st_size),
        "Content-Disposition": 'attachment; filename="ubetra-wear.apk"',
    }
    if request.method == "HEAD":
        return Response(status_code=200, media_type="application/vnd.android.package-archive", headers=headers)
    return FileResponse(
        apk,
        media_type="application/vnd.android.package-archive",
        filename="ubetra-wear.apk",
        headers={"Cache-Control": "no-cache"},
    )


if FRONTEND_DIR.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIR), name="assets")

    _ASSET_REF = re.compile(r'(/assets/[\w.-]+\.(?:js|css))(?=")')

    def _versioned_index() -> str:
        html = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")

        def stamp(match: re.Match) -> str:
            path = FRONTEND_DIR / match.group(1).removeprefix("/assets/")
            try:
                return f"{match.group(1)}?v={int(path.stat().st_mtime)}"
            except OSError:
                return match.group(1)

        return _ASSET_REF.sub(stamp, html)

    @app.middleware("http")
    async def no_stale_shell(request: Request, call_next):
        response = await call_next(request)
        path = request.url.path
        if (path == "/" or path == "/sw.js" or path.startswith("/assets/")) and "cache-control" not in response.headers:
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/")
    def index() -> HTMLResponse:
        return HTMLResponse(_versioned_index(), headers={"Cache-Control": "no-cache"})

    @app.get("/manifest.webmanifest")
    def manifest(request: Request, style: str = "") -> JSONResponse:
        chosen = (style or request.cookies.get("ubetra_icon_style") or DEFAULT_ICON_STYLE).strip().lower()
        if chosen not in ICON_STYLES:
            chosen = DEFAULT_ICON_STYLE
        prefix = f"/icons/{chosen}"
        return JSONResponse(
            {
                "id": "/",
                "name": "UBETRA",
                "short_name": "UBETRA",
                "description": "Private shared log",
                "start_url": "/",
                "scope": "/",
                "display": "standalone",
                "display_override": ["standalone", "minimal-ui"],
                "background_color": "#1a1a1a",
                "theme_color": "#1a1a1a",
                "orientation": "portrait-primary",
                "icons": [
                    {
                        "src": f"{prefix}/icon-192.png",
                        "sizes": "192x192",
                        "type": "image/png",
                        "purpose": "any",
                    },
                    {
                        "src": f"{prefix}/icon-512.png",
                        "sizes": "512x512",
                        "type": "image/png",
                        "purpose": "any",
                    },
                    {
                        "src": f"{prefix}/icon-512-maskable.png",
                        "sizes": "512x512",
                        "type": "image/png",
                        "purpose": "maskable",
                    },
                ],
                "shortcuts": [
                    {
                        "name": "Log orgasm",
                        "short_name": "Log",
                        "description": "Log an orgasm or play session",
                        "url": "/#/quick/log",
                    },
                    {
                        "name": "Lock",
                        "short_name": "Lock",
                        "description": "Open chastity lock controls",
                        "url": "/#/quick/lock",
                    },
                ],
            },
            media_type="application/manifest+json",
            headers={"Cache-Control": "no-cache"},
        )

    @app.get("/sw.js")
    def service_worker() -> FileResponse:
        return FileResponse(
            FRONTEND_DIR / "sw.js",
            media_type="application/javascript",
            headers={"Cache-Control": "no-cache"},
        )

    icons_dir = FRONTEND_DIR / "icons"
    if icons_dir.is_dir():
        app.mount("/icons", StaticFiles(directory=icons_dir), name="icons")

    @app.get("/settings")
    def settings_spa_redirect(request: Request) -> RedirectResponse:
        """Legacy path links (e.g. chat key redeem) → hash-routed SPA."""
        qs = request.url.query
        target = "/#/settings" + (f"?{qs}" if qs else "")
        return RedirectResponse(url=target, status_code=302)