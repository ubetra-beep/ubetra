from datetime import datetime, timedelta
from typing import Annotated

import bcrypt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from jwt import InvalidTokenError
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import Membership, User, WatchDevice

# Wear access tokens are shorter than browser tokens and carry wdid.
# Pairing, refresh rotation, and revoke rules live in app.services.watch.
WATCH_ACCESS_TOKEN_MINUTES = 60 * 12

security = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))


def verify_login_password(plain: str, hashed: str) -> bool:
    """Accept the password as typed, or without stray spaces a phone keyboard can add."""
    if verify_password(plain, hashed):
        return True
    trimmed = (plain or "").strip()
    return bool(trimmed) and trimmed != plain and verify_password(trimmed, hashed)


def create_access_token(user_id: str) -> str:
    expire = datetime.utcnow() + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {"sub": user_id, "exp": expire}
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def create_watch_access_token(user_id: str, device_id: str) -> str:
    """Access JWT for one watch device. Revoke is enforced by the device row, not only exp."""
    expire = datetime.utcnow() + timedelta(minutes=WATCH_ACCESS_TOKEN_MINUTES)
    payload = {
        "sub": user_id,
        "wdid": device_id,
        "purpose": "watch",
        "exp": expire,
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def _require_live_watch(db: Session, user_id: str, device_id: str) -> None:
    device = db.get(WatchDevice, device_id)
    if device is None or device.user_id != user_id or device.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Watch access revoked")
    now = datetime.utcnow()
    seen = device.last_seen_at
    if seen is None or (now - seen).total_seconds() >= 60:
        device.last_seen_at = now
        db.add(device)
        db.commit()


def user_from_token(token: str, db: Session) -> User:
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token"
        ) from exc
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    device_id = payload.get("wdid")
    if payload.get("purpose") == "watch" or device_id:
        if not device_id:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Watch access revoked")
        _require_live_watch(db, user.id, str(device_id))
    return user


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
) -> User:
    token = credentials.credentials if credentials is not None else ""
    if not token:
        token = (request.query_params.get("token") or "").strip()
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    return user_from_token(token, db)


def get_membership(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Membership:
    membership = (
        db.query(Membership)
        .filter(Membership.dynamic_id == dynamic_id, Membership.user_id == user.id)
        .first()
    )
    if membership is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dynamic not found")
    return membership
