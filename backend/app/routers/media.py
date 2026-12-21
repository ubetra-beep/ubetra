"""Optional Media Library: tag search, collector proxy, Domme-gated playback."""
from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth import get_current_user, get_membership
from ..database import get_db
from ..models import Dynamic, Membership, User
from ..plugins.media.ai import enrich_tags, llm_forward_headers, public_llm_status, suggest_niches
from ..plugins.media.collector import (
    CollectorError,
    cancel_job,
    collect,
    collector_status,
    enrich_via_sidecar,
    get_job,
    history,
    list_jobs,
)
from ..plugins.media.library import list_creators, list_tags, search_videos
from ..plugins.media.paths import info_sidecar, resolve_video
from ..plugins.media.playback import playback_state
from ..plugins.media.preview import ensure_preview
from ..services.features import is_feature_enabled
from ..services.redgifs_media import mime_for, root_ok
from ..services.settings_policy import is_dominant

router = APIRouter()


class CollectIn(BaseModel):
    query: str = Field(..., min_length=1)
    kind: str = "auto"
    tag: str = ""
    limit: int = Field(5, ge=1, le=50)
    use_ai: bool = False


class GrantIn(BaseModel):
    granted: bool


class SuggestIn(BaseModel):
    query: str = Field(..., min_length=1)


class EnrichIn(BaseModel):
    creator: str
    filename: str


def _dynamic_or_404(db: Session, dynamic_id: str) -> Dynamic:
    dynamic = db.get(Dynamic, dynamic_id)
    if dynamic is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dynamic not found")
    return dynamic


def _require_feature(dynamic: Dynamic) -> None:
    if not is_feature_enabled(dynamic, "media_library"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media library is not enabled")


def _collector_http(exc: CollectorError) -> HTTPException:
    code = exc.status_code if exc.status_code in {400, 401, 403, 404, 503} else 502
    return HTTPException(status_code=code, detail=exc.detail)


@router.get("/dynamics/{dynamic_id}/media/status")
def media_status(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    membership = get_membership(dynamic_id, user, db)
    dynamic = _dynamic_or_404(db, dynamic_id)
    state = playback_state(db, membership, dynamic)
    return {
        **state,
        "library_ok": root_ok(),
        "collector": collector_status(),
        "ai": public_llm_status(user, dynamic),
        "layout": "vault/redgifs/<creator>/",
    }


@router.get("/dynamics/{dynamic_id}/media/library")
def media_library(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    q: str = "",
    creator: str = "",
    tags: str = Query("", description="Comma-separated niches"),
) -> dict:
    membership = get_membership(dynamic_id, user, db)
    dynamic = _dynamic_or_404(db, dynamic_id)
    _require_feature(dynamic)
    selected = [item.strip() for item in tags.split(",") if item.strip()]
    videos = search_videos(query=q, tags=selected, creator=creator)
    state = playback_state(db, membership, dynamic)
    return {
        "ok": root_ok(),
        "playback": state,
        "tags": list_tags(),
        "creators": list_creators(),
        "videos": videos,
        "count": len(videos),
    }


@router.get("/dynamics/{dynamic_id}/media/tags")
def media_tags(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    get_membership(dynamic_id, user, db)
    dynamic = _dynamic_or_404(db, dynamic_id)
    _require_feature(dynamic)
    return {"tags": list_tags(), "creators": list_creators()}


def _serve_video(
    *,
    dynamic_id: str,
    creator: str,
    filename: str,
    user: User,
    db: Session,
    preview: bool,
):
    membership = get_membership(dynamic_id, user, db)
    dynamic = _dynamic_or_404(db, dynamic_id)
    _require_feature(dynamic)
    try:
        path = resolve_video(creator, filename)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    state = playback_state(db, membership, dynamic)
    if preview or state["preview_only"]:
        if state["preview_only"] and not preview:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=state["status_label"],
            )
        try:
            clip = ensure_preview(path)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=f"Preview unavailable: {exc}") from exc
        return FileResponse(
            clip,
            media_type="video/mp4",
            filename=f"preview-{path.name}",
            headers={"Cache-Control": "private, max-age=60", "X-Ubetra-Playback": "preview"},
        )
    return FileResponse(
        path,
        media_type=mime_for(path),
        filename=path.name,
        headers={"Cache-Control": "private, max-age=120", "X-Ubetra-Playback": "full"},
    )


@router.get("/dynamics/{dynamic_id}/media/stream/{creator}/{filename}")
def stream_full(
    dynamic_id: str,
    creator: str,
    filename: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    return _serve_video(
        dynamic_id=dynamic_id,
        creator=creator,
        filename=filename,
        user=user,
        db=db,
        preview=False,
    )


@router.get("/dynamics/{dynamic_id}/media/preview/{creator}/{filename}")
def stream_preview(
    dynamic_id: str,
    creator: str,
    filename: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    return _serve_video(
        dynamic_id=dynamic_id,
        creator=creator,
        filename=filename,
        user=user,
        db=db,
        preview=True,
    )


@router.delete("/dynamics/{dynamic_id}/media/file/{creator}/{filename}")
def delete_video(
    dynamic_id: str,
    creator: str,
    filename: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    membership = get_membership(dynamic_id, user, db)
    dynamic = _dynamic_or_404(db, dynamic_id)
    _require_feature(dynamic)
    if not is_dominant(membership) and playback_state(db, membership, dynamic)["paired"]:
        raise HTTPException(status_code=403, detail="Only the keyholder can delete library files")
    try:
        path = resolve_video(creator, filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    sidecar = info_sidecar(path)
    path.unlink(missing_ok=True)
    if sidecar.is_file():
        sidecar.unlink(missing_ok=True)
    return {"ok": True}


@router.put("/dynamics/{dynamic_id}/media/playback-grant")
def set_playback_grant(
    dynamic_id: str,
    payload: GrantIn,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    membership = get_membership(dynamic_id, user, db)
    dynamic = _dynamic_or_404(db, dynamic_id)
    _require_feature(dynamic)
    if not is_dominant(membership):
        raise HTTPException(status_code=403, detail="Only the keyholder can grant full playback")
    dynamic.media_full_playback = bool(payload.granted)
    db.add(dynamic)
    db.commit()
    db.refresh(dynamic)
    return playback_state(db, membership, dynamic)


@router.post("/dynamics/{dynamic_id}/media/collect")
def media_collect(
    dynamic_id: str,
    payload: CollectIn,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    get_membership(dynamic_id, user, db)
    dynamic = _dynamic_or_404(db, dynamic_id)
    _require_feature(dynamic)
    query = payload.query.strip()
    tag = payload.tag.strip()
    kind = payload.kind
    ai_plan = None
    if payload.use_ai:
        ai_plan = suggest_niches(
            user=user,
            dynamic=dynamic,
            db=db,
            query=query,
            known_tags=[row["id"] for row in list_tags()],
        )
        if ai_plan.get("queries"):
            query = ai_plan["queries"][0]
        if not tag and ai_plan.get("niches"):
            tag = ai_plan["niches"][0]
            kind = kind if kind != "auto" else "tag"
    try:
        job = collect(query, kind=kind, tag=tag, limit=payload.limit)
    except CollectorError as exc:
        raise _collector_http(exc) from exc
    job["ai"] = ai_plan
    return job


@router.get("/dynamics/{dynamic_id}/media/jobs")
def media_jobs(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    get_membership(dynamic_id, user, db)
    dynamic = _dynamic_or_404(db, dynamic_id)
    _require_feature(dynamic)
    try:
        return list_jobs()
    except CollectorError as exc:
        raise _collector_http(exc) from exc


@router.get("/dynamics/{dynamic_id}/media/jobs/{job_id}")
def media_job(
    dynamic_id: str,
    job_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    get_membership(dynamic_id, user, db)
    dynamic = _dynamic_or_404(db, dynamic_id)
    _require_feature(dynamic)
    try:
        return get_job(job_id)
    except CollectorError as exc:
        raise _collector_http(exc) from exc


@router.post("/dynamics/{dynamic_id}/media/jobs/{job_id}/cancel")
def media_cancel_job(
    dynamic_id: str,
    job_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    get_membership(dynamic_id, user, db)
    dynamic = _dynamic_or_404(db, dynamic_id)
    _require_feature(dynamic)
    try:
        return cancel_job(job_id)
    except CollectorError as exc:
        raise _collector_http(exc) from exc


@router.get("/dynamics/{dynamic_id}/media/history")
def media_history(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    get_membership(dynamic_id, user, db)
    dynamic = _dynamic_or_404(db, dynamic_id)
    _require_feature(dynamic)
    try:
        return history()
    except CollectorError as exc:
        raise _collector_http(exc) from exc


@router.post("/dynamics/{dynamic_id}/media/ai/suggest")
def media_ai_suggest(
    dynamic_id: str,
    payload: SuggestIn,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    get_membership(dynamic_id, user, db)
    dynamic = _dynamic_or_404(db, dynamic_id)
    _require_feature(dynamic)
    return suggest_niches(
        user=user,
        dynamic=dynamic,
        db=db,
        query=payload.query,
        known_tags=[row["id"] for row in list_tags()],
    )


@router.post("/dynamics/{dynamic_id}/media/ai/enrich")
def media_ai_enrich(
    dynamic_id: str,
    payload: EnrichIn,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    get_membership(dynamic_id, user, db)
    dynamic = _dynamic_or_404(db, dynamic_id)
    _require_feature(dynamic)
    try:
        path = resolve_video(payload.creator, payload.filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    sidecar = info_sidecar(path)
    info = {}
    if sidecar.is_file():
        try:
            loaded = json.loads(sidecar.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                info = loaded
        except (OSError, json.JSONDecodeError):
            info = {}
    tags = info.get("tags") or info.get("categories") or []
    if isinstance(tags, str):
        tags = [tags]
    result = enrich_tags(
        user=user,
        dynamic=dynamic,
        db=db,
        creator=payload.creator,
        title=str(info.get("title") or path.stem),
        tags=[str(item) for item in tags],
    )
    # Also prove sidecar forwarding works when the collector is up. Failures stay local.
    forwarded = None
    try:
        forwarded = enrich_via_sidecar(
            {
                "title": str(info.get("title") or path.stem),
                "tags": [str(item) for item in tags],
                "creator": payload.creator,
            },
            llm_forward_headers(user, dynamic),
        )
    except CollectorError:
        forwarded = None
    if result.get("ok"):
        info["ubetra_enrichment"] = {"niches": result.get("niches") or [], "summary": result.get("summary") or ""}
        sidecar.write_text(json.dumps(info, indent=2), encoding="utf-8")
    result["sidecar"] = {"ok": bool(forwarded)} if forwarded is not None else {"ok": False}
    return result
