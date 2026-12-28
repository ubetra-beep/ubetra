"""Recent app use, so a camera request can skip the phone ring."""
from __future__ import annotations

import time

_seen: dict[str, float] = {}


def mark_open(membership_id: str) -> None:
    if membership_id:
        _seen[membership_id] = time.time()


def is_open(membership_id: str, window: float = 20) -> bool:
    seen = _seen.get(membership_id or "")
    return seen is not None and (time.time() - seen) <= window
