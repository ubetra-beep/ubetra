"""Browser censor (Edge + Tampermonkey) support endpoints.

- POST   /api/censor/browser-token   create/rotate the per-user script token (login required)
- GET    /api/censor/browser-token   whether a token exists
- DELETE /api/censor/browser-token   revoke it
- POST   /api/censor/classify        classify one image (script token required)

Uploaded images are classified in memory and never stored or logged.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from ..auth import get_current_user
from ..database import get_db
from ..models import CensorBrowserToken, User
from ..services import browser_censor

router = APIRouter(prefix="/censor", tags=["censor"])
_bearer = HTTPBearer(auto_error=False)

MAX_IMAGE_BYTES = 12 * 1024 * 1024
TOKEN_PREFIX = "ubc_"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@router.get("/browser-token")
def browser_token_status(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    row = db.query(CensorBrowserToken).filter(CensorBrowserToken.user_id == user.id).first()
    return {
        "exists": row is not None,
        "created_at": row.created_at.isoformat() + "Z" if row else None,
        "last_used_at": row.last_used_at.isoformat() + "Z" if row and row.last_used_at else None,
    }


@router.post("/browser-token")
def create_browser_token(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    db.query(CensorBrowserToken).filter(CensorBrowserToken.user_id == user.id).delete()
    row = CensorBrowserToken(user_id=user.id, token_hash=_hash(token), created_at=datetime.utcnow())
    db.add(row)
    db.commit()
    return {"token": token, "created_at": row.created_at.isoformat() + "Z"}


@router.delete("/browser-token")
def revoke_browser_token(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    n = db.query(CensorBrowserToken).filter(CensorBrowserToken.user_id == user.id).delete()
    db.commit()
    return {"revoked": bool(n)}


def _user_from_script_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
) -> User:
    token = credentials.credentials if credentials is not None else ""
    if not token:
        token = (request.headers.get("x-ubetra-censor-token") or "").strip()
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Censor token required")
    row = db.query(CensorBrowserToken).filter(CensorBrowserToken.token_hash == _hash(token)).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid censor token")
    user = db.get(User, row.user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid censor token")
    now = datetime.utcnow()
    if row.last_used_at is None or (now - row.last_used_at).total_seconds() > 300:
        row.last_used_at = now
        db.commit()
    return user


@router.post("/classify")
async def classify_image(
    request: Request,
    _user: Annotated[User, Depends(_user_from_script_token)],
) -> dict:
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image too large")
    data = await request.body()
    if not data:
        raise HTTPException(status_code=400, detail="Empty body")
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image too large")
    try:
        return await run_in_threadpool(browser_censor.classify_bytes, data)
    except browser_censor.InvalidImage as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except browser_censor.ClassifierUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    finally:
        del data
