"""Domme-gated playback: paired subs get a preview until the keyholder grants full video."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ...models import Dynamic, Membership
from ...services.features import is_feature_enabled
from ...services.settings_policy import is_dominant, is_dynamic_paired

PREVIEW_SECONDS = 1.5
PREVIEW_MESSAGE = "Preview only — full playback granted by Domme"


def playback_state(db: Session, membership: Membership, dynamic: Dynamic) -> dict:
    paired = is_dynamic_paired(db, dynamic.id)
    granted = bool(getattr(dynamic, "media_full_playback", False))
    dominant = is_dominant(membership)
    feature_on = is_feature_enabled(dynamic, "media_library")
    if not feature_on:
        full = True
        preview_only = False
    elif not paired:
        full = True
        preview_only = False
    elif dominant:
        full = True
        preview_only = False
    else:
        full = granted
        preview_only = not granted
    return {
        "feature_enabled": feature_on,
        "paired": paired,
        "you_are_dominant": dominant,
        "full_playback_granted": granted,
        "full_playback": full,
        "preview_only": preview_only,
        "preview_seconds": PREVIEW_SECONDS,
        "status_label": PREVIEW_MESSAGE if preview_only else "Full playback",
        "can_grant": dominant and paired,
    }


def can_stream_full(db: Session, membership: Membership, dynamic: Dynamic) -> bool:
    return bool(playback_state(db, membership, dynamic)["full_playback"])
