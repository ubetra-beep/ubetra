import csv
import io
import json
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from ..auth import get_current_user, get_membership
from ..database import get_db
from ..models import (
    ChastityBreak,
    ChastityBreakType,
    ChastityEndedKind,
    ChastityLimitProposal,
    ChastityLockup,
    ChastityRecordType,
    Dynamic,
    LockupStatus,
    Membership,
    PartnerRole,
    ProposalStatus,
    User,
)
from ..schemas import (
    ChastityBreakCreate,
    ChastityBreakFinish,
    ChastityBreakOut,
    ChastityBreakUpdate,
    ChastityBulkIn,
    ChastityBulkOut,
    ChastityHistoricalCreate,
    NextOrgasmOut,
    ChastityLimitProposalCreate,
    ChastityLimitProposalOut,
    ChastityLockupEnd,
    ChastityLockupNoteUpdate,
    ChastityLockupOut,
    ChastityLockupStart,
    ChastityLockupUpdate,
    ChastityOverviewOut,
    ChastityPartnerOverview,
    ChastityPartnerStats,
    ChastityPolicyUpdate,
    ChastitySettingsOut,
    ChastitySleepDefaultsOut,
    ChastitySleepNightLogIn,
    ChastityStatsOut,
    ChastitySubSetting,
    ChastitySubSettingUpdate,
    ChastityTimerExtend,
    TagPresetsOut,
    TagPresetsUpdate,
)
from ..services.features import is_feature_enabled
from ..services.tags import tags_to_list, tags_to_string
from ..services.chastity_release import effective_unlock_presets, serialize_unlock_presets
from ..services.chastity import (
    BREAK_TYPE_LABELS,
    EMERGENCY_BREAK_TYPES,
    sub_may_log_break,
    MAX_LOCK_PRESETS,
    active_break,
    active_lockup,
    chastity_subs,
    effective_locked_seconds,
    is_dominant,
    merge_chastity_tag_presets,
    partner_chastity_stats,
    partner_state,
    require_chastity_sub,
)
from ..services.tracking import format_duration, lockup_duration_seconds
from ..services.chat_events import post_system_event
from ..services.chastity_goals import (
    build_goals_progress,
    parse_goals,
    resolve_tracking_start,
    serialize_goals,
    set_cycle_extra,
    set_goal_reminder,
    _sub_memberships,
)

router = APIRouter(prefix="/dynamics", tags=["chastity"])


def require_chastity_feature(db: Session, dynamic_id: str) -> Dynamic:
    dynamic = db.get(Dynamic, dynamic_id)
    if dynamic is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dynamic not found")
    if not is_feature_enabled(dynamic, "chastity"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chastity is disabled for this dynamic. Turn it on in Menu → Features, or ask the keyholder.",
        )
    return dynamic


def _membership_map(db: Session, dynamic_id: str) -> dict[str, Membership]:
    return {
        m.id: m
        for m in db.query(Membership).filter(Membership.dynamic_id == dynamic_id).all()
    }


def _break_out(brk: ChastityBreak, memberships: dict[str, Membership]) -> ChastityBreakOut:
    creator = memberships.get(brk.created_by_membership_id)
    return ChastityBreakOut(
        id=brk.id,
        break_type=brk.break_type.value,
        break_reason=brk.break_reason,
        started_at=brk.started_at,
        ended_at=brk.ended_at,
        note=brk.note,
        tags=tags_to_list(getattr(brk, "tags", "") or ""),
        created_by_display_name=creator.display_name if creator else "Partner",
    )


def _timer_overdue(lockup: ChastityLockup, *, now: datetime | None = None) -> bool:
    when = now or datetime.utcnow()
    return bool(
        lockup.status == LockupStatus.active
        and lockup.planned_end_at
        and lockup.planned_end_at <= when
    )


def _lockup_out(lockup: ChastityLockup, memberships: dict[str, Membership]) -> ChastityLockupOut:
    for_member = memberships.get(lockup.for_membership_id)
    started_by = memberships.get(lockup.started_by_membership_id)
    ended_by = (
        memberships.get(lockup.ended_by_membership_id)
        if lockup.ended_by_membership_id
        else None
    )
    end = lockup.ended_at or datetime.utcnow()
    duration = format_duration(lockup_duration_seconds(lockup.started_at, end))
    locked_duration = format_duration(effective_locked_seconds(lockup, until=end))
    return ChastityLockupOut(
        id=lockup.id,
        for_membership_id=lockup.for_membership_id,
        for_display_name=for_member.display_name if for_member else "Partner",
        started_by_display_name=started_by.display_name if started_by else "Partner",
        ended_by_display_name=ended_by.display_name if ended_by else None,
        started_at=lockup.started_at,
        ended_at=lockup.ended_at,
        planned_end_at=lockup.planned_end_at,
        show_planned_end=bool(getattr(lockup, "show_planned_end", False)),
        device_notes=lockup.device_notes,
        release_notes=lockup.release_notes,
        tags=tags_to_list(getattr(lockup, "tags", "") or ""),
        ended_kind=getattr(lockup, "ended_kind", "") or "",
        goal_unmet=bool(getattr(lockup, "goal_unmet", False)),
        timer_overdue=_timer_overdue(lockup),
        record_type=lockup.record_type.value,
        status=lockup.status.value,
        duration_label=duration,
        locked_duration_label=locked_duration,
        breaks=[_break_out(brk, memberships) for brk in lockup.breaks],
    )


def _notify_timer_overdue_if_needed(db: Session, dynamic_id: str, lockup: ChastityLockup) -> None:
    """One-shot push to keyholders when planned_end_at has passed."""
    if not _timer_overdue(lockup):
        return
    if getattr(lockup, "timer_notified_at", None):
        return
    sub = db.get(Membership, lockup.for_membership_id)
    sub_name = sub.display_name if sub else "partner"
    from ..services.push import notify_keyholders_push

    notify_keyholders_push(
        db,
        dynamic_id=dynamic_id,
        title="Lock timer finished",
        body=f"{sub_name}'s planned lock time is up. Extend or confirm Released!",
        url=f"/#/dynamic/{dynamic_id}/chastity",
        tag=f"ubetra-chastity-timer-{lockup.id}",
    )
    lockup.timer_notified_at = datetime.utcnow()
    db.add(lockup)
    db.commit()


def _load_lockup(db: Session, dynamic_id: str, lockup_id: str) -> ChastityLockup:
    lockup = (
        db.query(ChastityLockup)
        .options(joinedload(ChastityLockup.breaks))
        .filter(
            ChastityLockup.id == lockup_id,
            ChastityLockup.dynamic_id == dynamic_id,
        )
        .first()
    )
    if lockup is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lockup not found")
    return lockup


def _parse_break_type(value: str) -> ChastityBreakType:
    try:
        return ChastityBreakType(value)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid break type") from exc


def _settings_out(db: Session, dynamic_id: str, membership: Membership) -> ChastitySettingsOut:
    memberships = db.query(Membership).filter(Membership.dynamic_id == dynamic_id).all()
    subs = [m for m in memberships if m.role == PartnerRole.submissive]
    dynamic = db.get(Dynamic, dynamic_id)
    return ChastitySettingsOut(
        max_lock_presets=MAX_LOCK_PRESETS,
        break_types=[{"id": key, "label": label} for key, label in BREAK_TYPE_LABELS.items()],
        emergency_break_types=[t.value for t in EMERGENCY_BREAK_TYPES],
        submissives=[
            ChastitySubSetting(
                membership_id=sub.id,
                display_name=sub.display_name,
                role=sub.role,
                chastity_enabled=sub.chastity_enabled,
                chastity_max_lock_hours=sub.chastity_max_lock_hours,
                enrollment_requested=bool(getattr(sub, "chastity_enrollment_requested", False)),
            )
            for sub in subs
        ],
        you_are_dominant=is_dominant(membership),
        you_membership_id=membership.id,
        can_disable_chastity=is_dominant(membership),
        can_enable_self=False,
        any_enabled=bool(chastity_subs(memberships)),
        sub_can_delete_breaks=bool(
            getattr(dynamic, "chastity_sub_can_delete_breaks", True) if dynamic else True
        ),
        auto_relock_after_orgasm=bool(
            getattr(dynamic, "chastity_auto_relock_after_orgasm", True) if dynamic else True
        ),
        unlock_presets=effective_unlock_presets(dynamic),
    )


def _summary_label(partners: list[ChastityPartnerOverview]) -> str:
    tracked = [p for p in partners if p.chastity_enabled]
    if not tracked:
        return "Chastity not enabled for any submissive"
    locked = next((p for p in tracked if p.state == "locked"), None)
    if locked:
        return f"{locked.name} locked for {locked.current_duration_label}"
    on_break = next((p for p in tracked if p.state == "on_break"), None)
    if on_break:
        return f"{on_break.name} on break for {on_break.break_duration_label}"
    free = next((p for p in tracked if p.free_duration_label), None)
    if free:
        return f"{free.name} free for {free.free_duration_label}"
    return "No lockup history yet"


@router.get("/{dynamic_id}/chastity/tags", response_model=TagPresetsOut)
def get_chastity_tag_presets(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> TagPresetsOut:
    require_chastity_feature(db, dynamic_id)
    get_membership(dynamic_id, user, db)
    dynamic = db.get(Dynamic, dynamic_id)
    assert dynamic is not None
    from ..services.chastity import effective_chastity_tag_presets

    return TagPresetsOut(presets=effective_chastity_tag_presets(dynamic))


@router.put("/{dynamic_id}/chastity/tags", response_model=TagPresetsOut)
def update_chastity_tag_presets(
    dynamic_id: str,
    payload: TagPresetsUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> TagPresetsOut:
    """Either partner may update shared chastity tag presets (custom tags become permanent)."""
    require_chastity_feature(db, dynamic_id)
    get_membership(dynamic_id, user, db)
    dynamic = db.get(Dynamic, dynamic_id)
    assert dynamic is not None
    dynamic.chastity_tag_presets = tags_to_string(payload.presets)
    db.commit()
    return TagPresetsOut(presets=tags_to_list(dynamic.chastity_tag_presets or ""))


@router.get("/{dynamic_id}/chastity/settings", response_model=ChastitySettingsOut)
def get_chastity_settings(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastitySettingsOut:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    return _settings_out(db, dynamic_id, membership)


@router.put("/{dynamic_id}/chastity/settings", response_model=ChastitySettingsOut)
def update_chastity_settings(
    dynamic_id: str,
    payload: ChastitySubSettingUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastitySettingsOut:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    target = (
        db.query(Membership)
        .filter(
            Membership.id == payload.membership_id,
            Membership.dynamic_id == dynamic_id,
        )
        .first()
    )
    if target is None or target.role != PartnerRole.submissive:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid submissive")

    if not is_dominant(membership):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the keyholder can enable or disable chastity for a submissive.",
        )

    allowed_hours = {preset["hours"] for preset in MAX_LOCK_PRESETS}
    if payload.chastity_max_lock_hours not in allowed_hours:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid max lock time")

    if not payload.chastity_enabled and active_lockup(db, dynamic_id, target.id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="End the active lockup before disabling chastity for this submissive.",
        )

    was_enabled = bool(target.chastity_enabled)
    target.chastity_enabled = payload.chastity_enabled
    target.chastity_max_lock_hours = payload.chastity_max_lock_hours
    target.chastity_enrollment_requested = False
    if was_enabled != payload.chastity_enabled:
        action = "enabled" if payload.chastity_enabled else "disabled"
        post_system_event(
            db,
            dynamic_id,
            membership,
            f"{action} chastity for {target.display_name}",
        )
    db.commit()
    return _settings_out(db, dynamic_id, membership)


@router.post("/{dynamic_id}/chastity/enrollment-request", response_model=ChastitySettingsOut)
def request_chastity_enrollment(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastitySettingsOut:
    """Removed: chastity no longer uses enrollment requests (410)."""
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail="Chastity enrollment requests are no longer used. When the Chastity feature is on, tracking is available unless the keyholder disables it for you in Ground rules.",
    )


@router.post("/{dynamic_id}/chastity/enrollment-request/cancel", response_model=ChastitySettingsOut)
def cancel_chastity_enrollment_request(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastitySettingsOut:
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail="Chastity enrollment requests are no longer used.",
    )


@router.post("/{dynamic_id}/chastity/enrollment-request/{membership_id}/decline", response_model=ChastitySettingsOut)
def decline_chastity_enrollment_request(
    dynamic_id: str,
    membership_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastitySettingsOut:
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail="Chastity enrollment requests are no longer used.",
    )


@router.patch("/{dynamic_id}/chastity/policy", response_model=ChastitySettingsOut)
def update_chastity_policy(
    dynamic_id: str,
    payload: ChastityPolicyUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastitySettingsOut:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    dynamic = db.get(Dynamic, dynamic_id)
    if dynamic is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dynamic not found")
    from ..services.settings_policy import can_manage_settings

    if not can_manage_settings(db, membership, dynamic):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the keyholder can change chastity policy.",
        )
    if payload.sub_can_delete_breaks is not None:
        dynamic.chastity_sub_can_delete_breaks = payload.sub_can_delete_breaks
        post_system_event(
            db,
            dynamic_id,
            membership,
            (
                "allowed temporary unlock log deletion by sub"
                if payload.sub_can_delete_breaks
                else "disallowed temporary unlock log deletion by sub"
            ),
        )
    if payload.auto_relock_after_orgasm is not None:
        dynamic.chastity_auto_relock_after_orgasm = payload.auto_relock_after_orgasm
        post_system_event(
            db,
            dynamic_id,
            membership,
            (
                "enabled auto re-lock after orgasm"
                if payload.auto_relock_after_orgasm
                else "disabled auto re-lock after orgasm"
            ),
        )
    if payload.unlock_presets is not None:
        dynamic.chastity_unlock_presets = serialize_unlock_presets(payload.unlock_presets)
        post_system_event(
            db,
            dynamic_id,
            membership,
            "updated chastity unlock presets",
        )
    db.commit()
    return _settings_out(db, dynamic_id, membership)


@router.get("/{dynamic_id}/chastity/overview", response_model=ChastityOverviewOut)
def chastity_overview(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastityOverviewOut:
    require_chastity_feature(db, dynamic_id)
    get_membership(dynamic_id, user, db)
    from ..services.sleep_defaults import sync_sleep_defaults

    sync_sleep_defaults(db, dynamic_id)
    memberships = db.query(Membership).filter(Membership.dynamic_id == dynamic_id).all()
    # Fire one-shot keyholder pushes for any overdue planned ends
    overdue = (
        db.query(ChastityLockup)
        .filter(
            ChastityLockup.dynamic_id == dynamic_id,
            ChastityLockup.status == LockupStatus.active,
            ChastityLockup.planned_end_at.isnot(None),
            ChastityLockup.planned_end_at <= datetime.utcnow(),
            ChastityLockup.timer_notified_at.is_(None),
        )
        .all()
    )
    for lockup in overdue:
        _notify_timer_overdue_if_needed(db, dynamic_id, lockup)
    partners = [ChastityPartnerOverview(**partner_state(db, dynamic_id, m)) for m in memberships]
    any_enabled = any(p.chastity_enabled for p in partners)
    return ChastityOverviewOut(
        partners=partners,
        any_enabled=any_enabled,
        summary_label=_summary_label(partners),
    )


@router.get("/{dynamic_id}/chastity-goals")
def get_chastity_goals(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    dynamic = db.get(Dynamic, dynamic_id)
    if dynamic is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dynamic not found")
    from ..services.switch_mode import sync_earned_gifts

    sync_earned_gifts(db, dynamic)
    db.commit()
    progress = build_goals_progress(db, dynamic)
    # Only keyholder sees live progress / countdown
    if not is_dominant(membership):
        return {
            "goals": [],
            "archived_goals": [],
            "active_count": 0,
            "archived_count": 0,
            "header_hidden": True,
            "requirement_catalog": progress["requirement_catalog"],
            "goal_kinds": progress["goal_kinds"],
            "start_modes": progress.get("start_modes", []),
            "archive_reasons": progress.get("archive_reasons", []),
            "soft_max_requirements": progress["soft_max_requirements"],
            "baselines": None,
            "you_are_dominant": False,
            "config": {"goals": [], "header_hidden": True},
        }
    progress["you_are_dominant"] = True
    return progress


@router.put("/{dynamic_id}/chastity-goals")
def put_chastity_goals(
    dynamic_id: str,
    payload: dict,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    if not is_dominant(membership):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the keyholder can edit goals")
    dynamic = db.get(Dynamic, dynamic_id)
    if dynamic is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dynamic not found")

    raw = payload if isinstance(payload, dict) else {}
    previous = parse_goals(getattr(dynamic, "chastity_goals", None))
    prev_by_id = {g["id"]: g for g in previous["goals"]}
    data = parse_goals(json.dumps(raw))
    raw_goals = raw.get("goals") if isinstance(raw.get("goals"), list) else []
    raw_by_id = {
        str(item.get("id")): item
        for item in raw_goals
        if isinstance(item, dict) and item.get("id") is not None
    }
    resolve_flags = {
        str(g.get("id")): bool(g.get("resolve_reset"))
        for g in raw_goals
        if isinstance(g, dict) and g.get("id") is not None
    }
    now = datetime.utcnow().replace(microsecond=0)
    now_iso = now.isoformat() + "Z"
    subs = _sub_memberships(db, dynamic_id)
    default_sub = subs[0].id if len(subs) == 1 else None

    for goal in data["goals"]:
        old = prev_by_id.get(goal["id"])
        if old and len(old.get("history") or []) > len(goal.get("history") or []):
            goal["history"] = list(old.get("history") or [])
        raw_goal = raw_by_id.get(str(goal["id"]), {})
        if old and "ready_remind_at" not in raw_goal:
            goal["ready_remind_at"] = old.get("ready_remind_at")
        if old and "ready_remind_every_minutes" not in raw_goal:
            goal["ready_remind_every_minutes"] = old.get("ready_remind_every_minutes")
        if old and "ready_pushed_for" not in raw_goal:
            goal["ready_pushed_for"] = old.get("ready_pushed_for")
        if old and "cycle_extras" not in raw_goal:
            goal["cycle_extras"] = old.get("cycle_extras") or []
        if old and not goal.get("last_met_at"):
            goal["last_met_at"] = old.get("last_met_at")
        if not goal.get("for_membership_id") and default_sub:
            goal["for_membership_id"] = default_sub
        if old and int(goal.get("repeat_count") or 0) > int(old.get("repeat_count") or 0):
            hist = list(goal.get("history") or [])
            last = hist[-1] if hist else None
            if not last or last.get("outcome") not in {"gift", "cheated", "reset"}:
                hist.append({"at": now_iso, "outcome": "reset", "progress": ""})
                goal["history"] = hist[-100:]
                goal["last_met_at"] = None
                goal["bank_spent"] = []
                goal["ready_remind_at"] = None
                goal["ready_remind_every_minutes"] = None
                goal["ready_pushed_for"] = None
                goal["cycle_extras"] = []
        if not goal.get("created_at"):
            goal["created_at"] = now_iso
        if not goal.get("active", True):
            if not goal.get("archived_at"):
                goal["archived_at"] = now_iso
        else:
            goal["archived_at"] = None
            goal["archive_reason"] = None
        needs_resolve = resolve_flags.get(str(goal["id"]), False) or not goal.get("reset_at")
        if needs_resolve:
            sub_id = goal.get("for_membership_id") or default_sub
            reset_at, _label = resolve_tracking_start(
                db,
                dynamic_id=dynamic_id,
                sub_id=sub_id,
                start_mode=goal.get("start_mode") or "rolling",
            )
            goal["reset_at"] = reset_at.isoformat() + "Z"

    dynamic.chastity_goals = serialize_goals(data)
    db.commit()
    progress = build_goals_progress(db, dynamic)
    progress["you_are_dominant"] = True
    return progress


@router.post("/{dynamic_id}/chastity-goals/{goal_id}/remind")
def post_goal_remind(
    dynamic_id: str,
    goal_id: str,
    payload: dict,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    if not is_dominant(membership):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the keyholder can set gift reminders")
    dynamic = db.get(Dynamic, dynamic_id)
    if dynamic is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dynamic not found")
    raw = payload if isinstance(payload, dict) else {}
    remind_at = None
    if raw.get("remind_at"):
        try:
            remind_at = datetime.fromisoformat(str(raw["remind_at"]).replace("Z", "+00:00"))
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reminder time is not valid") from exc
    every = raw.get("every_minutes")
    return set_goal_reminder(
        db,
        dynamic,
        goal_id,
        remind_at=remind_at,
        every_minutes=int(every) if every else None,
    )


@router.post("/{dynamic_id}/chastity-goals/{goal_id}/cycle-extra")
def post_goal_cycle_extra(
    dynamic_id: str,
    goal_id: str,
    payload: dict,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    if not is_dominant(membership):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the keyholder can change this gift")
    dynamic = db.get(Dynamic, dynamic_id)
    if dynamic is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dynamic not found")
    raw = payload if isinstance(payload, dict) else {}
    remove_index = raw.get("remove_index")
    try:
        value = float(raw.get("value") or 0)
    except (TypeError, ValueError):
        value = 0
    return set_cycle_extra(
        db,
        dynamic,
        goal_id,
        confession_id=raw.get("confession_id") or None,
        req_type=str(raw.get("type") or ""),
        value=value,
        tag=raw.get("tag") or None,
        remove_index=int(remove_index) if remove_index is not None and remove_index != "" else None,
    )


@router.get("/{dynamic_id}/chastity/stats", response_model=ChastityStatsOut)
def chastity_stats(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastityStatsOut:
    require_chastity_feature(db, dynamic_id)
    get_membership(dynamic_id, user, db)
    memberships = db.query(Membership).filter(Membership.dynamic_id == dynamic_id).all()
    partners = [
        ChastityPartnerStats(**partner_chastity_stats(db, dynamic_id, membership))
        for membership in memberships
        if membership.role == PartnerRole.submissive
    ]
    any_enabled = any(p.chastity_enabled for p in partners)
    overview_partners = [ChastityPartnerOverview(**partner_state(db, dynamic_id, m)) for m in memberships]
    return ChastityStatsOut(
        partners=partners,
        any_enabled=any_enabled,
        summary_label=_summary_label(overview_partners),
    )


@router.get("/{dynamic_id}/chastity", response_model=list[ChastityLockupOut])
def list_lockups(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    on: str = Query(default=""),
) -> list[ChastityLockupOut]:
    require_chastity_feature(db, dynamic_id)
    get_membership(dynamic_id, user, db)
    from ..services.chastity_orgasm_repair import repair_missed_orgasm_releases

    repair_missed_orgasm_releases(db, dynamic_id)
    from ..services.sleep_defaults import sync_sleep_defaults

    sync_sleep_defaults(db, dynamic_id)
    memberships = _membership_map(db, dynamic_id)
    enabled_sub_ids = {
        m.id for m in memberships.values() if m.role == PartnerRole.submissive and m.chastity_enabled
    }
    query = (
        db.query(ChastityLockup)
        .options(joinedload(ChastityLockup.breaks))
        .filter(
            ChastityLockup.dynamic_id == dynamic_id,
            ChastityLockup.for_membership_id.in_(enabled_sub_ids or [""]),
        )
    )
    day_key = (on or "").strip()
    if day_key:
        try:
            day = datetime.fromisoformat(day_key).date()
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid date") from exc
        window_start = datetime.combine(day, datetime.min.time()) - timedelta(days=1)
        window_end = window_start + timedelta(days=3)
        query = query.filter(
            ChastityLockup.started_at < window_end,
            or_(ChastityLockup.ended_at.is_(None), ChastityLockup.ended_at > window_start),
        )
    query = query.order_by(ChastityLockup.started_at.desc())
    if not day_key:
        query = query.limit(100)
    lockups = query.all()
    if not enabled_sub_ids:
        return []
    seen = set()
    unique = []
    for lockup in lockups:
        if lockup.id in seen:
            continue
        seen.add(lockup.id)
        unique.append(lockup)
    return [_lockup_out(lockup, memberships) for lockup in unique]


@router.get("/{dynamic_id}/chastity/sleep-defaults", response_model=ChastitySleepDefaultsOut)
def get_sleep_defaults(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastitySleepDefaultsOut:
    require_chastity_feature(db, dynamic_id)
    get_membership(dynamic_id, user, db)
    from ..services.sleep_defaults import sync_sleep_defaults

    payload = sync_sleep_defaults(db, dynamic_id)
    return ChastitySleepDefaultsOut(**payload)


@router.post("/{dynamic_id}/chastity/sleep-nights", response_model=ChastitySleepDefaultsOut)
def log_chastity_sleep_night(
    dynamic_id: str,
    payload: ChastitySleepNightLogIn,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastitySleepDefaultsOut:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    target = (
        db.query(Membership)
        .filter(
            Membership.id == payload.for_membership_id,
            Membership.dynamic_id == dynamic_id,
        )
        .first()
    )
    if target is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid partner")
    require_chastity_sub(target)
    if not is_dominant(membership) and membership.id != target.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the keyholder or that submissive can log sleep for this night.",
        )
    from ..services.sleep_defaults import log_sleep_night, sync_sleep_defaults

    try:
        log_sleep_night(
            db,
            dynamic_id=dynamic_id,
            membership=target,
            actor=membership,
            night_date=payload.night_date,
            status=payload.status,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    post_system_event(
        db,
        dynamic_id,
        membership,
        (
            f"logged locked sleep for {target.display_name} on {payload.night_date}"
            if payload.status == "locked"
            else f"logged a sleep unlock for {target.display_name} on {payload.night_date}"
        ),
    )
    db.commit()
    return ChastitySleepDefaultsOut(**sync_sleep_defaults(db, dynamic_id))


@router.get("/{dynamic_id}/chastity/next-orgasm", response_model=NextOrgasmOut)
def next_orgasm_after(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    for_membership_id: str = Query(),
    after: datetime = Query(),
) -> NextOrgasmOut:
    require_chastity_feature(db, dynamic_id)
    get_membership(dynamic_id, user, db)
    from ..services.chastity import next_logged_orgasm

    found = next_logged_orgasm(db, dynamic_id, for_membership_id, after)
    if found is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No orgasm is logged after that start.",
        )
    entry, label = found
    return NextOrgasmOut(entry_id=entry.id, occurred_at=entry.occurred_at, label=label)


@router.post(
    "/{dynamic_id}/chastity/start",
    response_model=ChastityLockupOut,
    status_code=status.HTTP_201_CREATED,
)
def start_lockup(
    dynamic_id: str,
    payload: ChastityLockupStart,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastityLockupOut:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    target = (
        db.query(Membership)
        .filter(
            Membership.id == payload.for_membership_id,
            Membership.dynamic_id == dynamic_id,
        )
        .first()
    )
    if target is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid partner")
    require_chastity_sub(target)

    if not is_dominant(membership) and membership.id != target.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the dominant or the locked submissive can start a lockup.",
        )

    if active_lockup(db, dynamic_id, target.id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This submissive already has an active lockup. End it before starting another.",
        )

    from ..services.chastity import as_naive_utc, assert_no_lockup_overlap, validate_planned_end

    from ..services.client_events import (
        clean_client_event_id,
        remember_client_event,
        stamp_updated_at,
    )

    cid = clean_client_event_id(payload.client_event_id)
    if cid:
        prior = db.query(ChastityLockup).filter(ChastityLockup.client_event_id == cid).first()
        if prior is not None:
            if prior.dynamic_id != dynamic_id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="client_event_id belongs to another dynamic",
                )
            return _lockup_out(_load_lockup(db, dynamic_id, prior.id), _membership_map(db, dynamic_id))

    started_at = as_naive_utc(payload.started_at) or datetime.utcnow()
    planned_end_at = as_naive_utc(payload.planned_end_at)

    validate_planned_end(target, started_at, planned_end_at)
    assert_no_lockup_overlap(
        db,
        dynamic_id=dynamic_id,
        for_membership_id=target.id,
        started_at=started_at,
        ended_at=None,
    )

    lockup = ChastityLockup(
        dynamic_id=dynamic_id,
        for_membership_id=target.id,
        started_by_membership_id=membership.id,
        device_notes=payload.device_notes.strip(),
        started_at=started_at,
        planned_end_at=planned_end_at,
        show_planned_end=bool(payload.show_planned_end) if planned_end_at else False,
        status=LockupStatus.active,
        record_type=ChastityRecordType.normal,
        tags=tags_to_string(payload.tags),
        client_event_id=cid or None,
        updated_at=stamp_updated_at(None, payload.updated_at),
    )
    db.add(lockup)
    dynamic = db.get(Dynamic, dynamic_id)
    if dynamic is not None:
        merge_chastity_tag_presets(dynamic, payload.tags)
    post_system_event(
        db,
        dynamic_id,
        membership,
        f"started chastity lockup for {target.display_name}",
    )
    remember_client_event(
        db,
        dynamic_id=dynamic_id,
        client_event_id=cid,
        kind="chastity_start",
        resource_id=lockup.id,
        updated_at=lockup.updated_at,
    )
    db.commit()
    lockup = _load_lockup(db, dynamic_id, lockup.id)
    return _lockup_out(lockup, _membership_map(db, dynamic_id))


@router.post(
    "/{dynamic_id}/chastity/historical",
    response_model=ChastityLockupOut,
    status_code=status.HTTP_201_CREATED,
)
def create_historical_lockup(
    dynamic_id: str,
    payload: ChastityHistoricalCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastityLockupOut:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    target = (
        db.query(Membership)
        .filter(
            Membership.id == payload.for_membership_id,
            Membership.dynamic_id == dynamic_id,
        )
        .first()
    )
    if target is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid partner")
    require_chastity_sub(target)
    if not is_dominant(membership) and membership.id != target.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the dominant or that submissive can log a past lockup.",
        )

    from ..services.chastity import as_naive_utc, assert_no_lockup_overlap

    started_at = as_naive_utc(payload.started_at)
    ended_at = as_naive_utc(payload.ended_at)
    if started_at is None or ended_at is None or ended_at <= started_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="End must be after start")

    assert_no_lockup_overlap(
        db,
        dynamic_id=dynamic_id,
        for_membership_id=target.id,
        started_at=started_at,
        ended_at=ended_at,
    )

    lockup = ChastityLockup(
        dynamic_id=dynamic_id,
        for_membership_id=target.id,
        started_by_membership_id=membership.id,
        started_at=started_at,
        ended_at=ended_at,
        device_notes=payload.note.strip(),
        status=LockupStatus.ended,
        record_type=ChastityRecordType.historical,
        ended_kind=payload.ended_kind or ChastityEndedKind.historical.value,
        tags=tags_to_string(payload.tags),
    )
    db.add(lockup)
    dynamic = db.get(Dynamic, dynamic_id)
    if dynamic is not None:
        merge_chastity_tag_presets(dynamic, payload.tags)
    post_system_event(
        db,
        dynamic_id,
        membership,
        f"logged past chastity lockup for {target.display_name}",
    )
    db.commit()
    lockup = _load_lockup(db, dynamic_id, lockup.id)
    return _lockup_out(lockup, _membership_map(db, dynamic_id))


HISTORICAL_CSV_HEADERS = ["event", "submissive", "started_at", "ended_at", "note", "tags"]


def _historical_csv_template_body(example_name: str = "Prince") -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(HISTORICAL_CSV_HEADERS)
    writer.writerow(
        [
            "lock",
            example_name,
            "2026-06-20T10:20:00",
            "2026-07-21T06:22:00",
            "Imported lock period — unlock rows below become temporary unlocks",
            "artebu",
        ]
    )
    writer.writerow(
        [
            "unlock",
            example_name,
            "2026-06-26T00:30:00",
            "2026-06-26T06:31:00",
            "",
            "Discomfort",
        ]
    )
    writer.writerow(
        [
            "unlock",
            example_name,
            "2026-06-27T22:23:00",
            "2026-06-28T07:11:00",
            "",
            "Sleep",
        ]
    )
    writer.writerow(
        [
            "lock",
            example_name,
            "2026-07-21T08:00:00",
            "2026-07-22T12:00:00",
            "Short follow-up lock",
            "artebu",
        ]
    )
    writer.writerow(
        [
            "unlock",
            example_name,
            "2026-07-21T22:20:00",
            "2026-07-22T06:38:00",
            "",
            "Sleep",
        ]
    )
    return buf.getvalue()


def _parse_csv_datetime(raw: str) -> datetime:
    text = (raw or "").strip()
    if not text:
        raise ValueError("missing datetime")
    text = text.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%m/%d/%Y %H:%M", "%m/%d/%Y %I:%M %p"):
            try:
                return datetime.strptime(text, fmt)
            except ValueError:
                continue
    raise ValueError(f"Unrecognized datetime: {raw}")


def _resolve_sub_for_csv(
    db: Session,
    dynamic_id: str,
    label: str,
    enrolled: list[Membership],
) -> Membership | None:
    key = (label or "").strip().lower()
    if not key:
        return enrolled[0] if len(enrolled) == 1 else None
    for m in enrolled:
        if m.display_name.lower() == key:
            return m
        user = db.get(User, m.user_id)
        if user and (user.username or "").lower() == key:
            return m
    return None


@router.get("/{dynamic_id}/chastity/historical/csv-template")
def download_historical_csv_template(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    require_chastity_feature(db, dynamic_id)
    get_membership(dynamic_id, user, db)
    subs = (
        db.query(Membership)
        .options(joinedload(Membership.user))
        .filter(
            Membership.dynamic_id == dynamic_id,
            Membership.role == PartnerRole.submissive,
            Membership.chastity_enabled.is_(True),
        )
        .all()
    )
    example = "Prince"
    if subs:
        example = (subs[0].user.username if subs[0].user else None) or subs[0].display_name
    body = _historical_csv_template_body(example)
    return Response(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="ubetra-chastity-history-template.csv"'
        },
    )


def _csv_stamp(value: datetime | None) -> str:
    if value is None:
        return ""
    return value.strftime("%Y-%m-%dT%H:%M:%S")


@router.get("/{dynamic_id}/chastity/historical/export-csv")
def export_chastity_history_csv(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    require_chastity_feature(db, dynamic_id)
    get_membership(dynamic_id, user, db)
    memberships = _membership_map(db, dynamic_id)
    lockups = (
        db.query(ChastityLockup)
        .options(joinedload(ChastityLockup.breaks))
        .filter(ChastityLockup.dynamic_id == dynamic_id)
        .order_by(ChastityLockup.started_at.asc())
        .all()
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(HISTORICAL_CSV_HEADERS)
    for lockup in lockups:
        sub = memberships.get(lockup.for_membership_id)
        name = sub.display_name if sub else ""
        writer.writerow([
            "lock",
            name,
            _csv_stamp(lockup.started_at),
            _csv_stamp(lockup.ended_at),
            (lockup.device_notes or "").replace("\n", " ").strip(),
            ",".join(tags_to_list(lockup.tags or "")),
        ])
        for brk in sorted(lockup.breaks or [], key=lambda b: b.started_at or datetime.min):
            writer.writerow([
                "unlock",
                name,
                _csv_stamp(brk.started_at),
                _csv_stamp(brk.ended_at),
                (brk.note or "").replace("\n", " ").strip(),
                ",".join(tags_to_list(brk.tags or "")),
            ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="ubetra-chastity-history.csv"'},
    )


@router.post("/{dynamic_id}/chastity/historical/import-csv")
async def import_historical_csv(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    file: UploadFile = File(...),
) -> dict:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV must be UTF-8") from exc

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty CSV")
    headers = {h.strip().lower(): h for h in reader.fieldnames if h}
    required = ["submissive", "started_at", "ended_at"]
    for key in required:
        if key not in headers:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"CSV must include columns: {', '.join(HISTORICAL_CSV_HEADERS)}",
            )

    enrolled = (
        db.query(Membership)
        .options(joinedload(Membership.user))
        .filter(
            Membership.dynamic_id == dynamic_id,
            Membership.role == PartnerRole.submissive,
            Membership.chastity_enabled.is_(True),
        )
        .all()
    )
    if not enrolled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Enable chastity for a submissive before importing history.",
        )

    from ..services.chastity import as_naive_utc, assert_no_lockup_overlap

    rows = list(reader)
    created_locks = 0
    created_unlocks = 0
    errors: list[str] = []
    # Pass 1 — lock periods (legacy rows without event= are treated as lock)
    for idx, row in enumerate(rows, start=2):
        try:
            event_raw = (
                (row.get(headers["event"]) or "").strip().lower()
                if "event" in headers
                else "lock"
            )
            if event_raw in ("", "lock", "lockup", "locked"):
                event_kind = "lock"
            elif event_raw in ("unlock", "break", "pause", "temp_unlock"):
                event_kind = "unlock"
            else:
                raise ValueError(f"Unknown event “{event_raw}” (use lock or unlock)")
            if event_kind != "lock":
                continue
            label = (row.get(headers["submissive"]) or "").strip()
            target = _resolve_sub_for_csv(db, dynamic_id, label, enrolled)
            if target is None:
                raise ValueError(f"Unknown submissive “{label}”")
            require_chastity_sub(target)
            started_at = as_naive_utc(_parse_csv_datetime(row.get(headers["started_at"]) or ""))
            ended_at = as_naive_utc(_parse_csv_datetime(row.get(headers["ended_at"]) or ""))
            if started_at is None or ended_at is None or ended_at <= started_at:
                raise ValueError("ended_at must be after started_at")
            note = (row.get(headers.get("note", "note")) or "").strip()[:500]
            tags_raw = (row.get(headers.get("tags", "tags")) or "").strip()
            tags = [t.strip() for t in tags_raw.replace(";", ",").split(",") if t.strip()]
            assert_no_lockup_overlap(
                db,
                dynamic_id=dynamic_id,
                for_membership_id=target.id,
                started_at=started_at,
                ended_at=ended_at,
            )
            db.add(
                ChastityLockup(
                    dynamic_id=dynamic_id,
                    for_membership_id=target.id,
                    started_by_membership_id=membership.id,
                    started_at=started_at,
                    ended_at=ended_at,
                    device_notes=note,
                    status=LockupStatus.ended,
                    record_type=ChastityRecordType.historical,
                    ended_kind=ChastityEndedKind.historical.value,
                    tags=tags_to_string(tags),
                )
            )
            dynamic = db.get(Dynamic, dynamic_id)
            if dynamic is not None:
                merge_chastity_tag_presets(dynamic, tags)
            created_locks += 1
        except HTTPException as exc:
            errors.append(f"Row {idx}: {exc.detail}")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Row {idx}: {exc}")

    if created_locks:
        db.flush()

    # Pass 2 — unlock / pause rows → ChastityBreak inside the covering lockup
    for idx, row in enumerate(rows, start=2):
        try:
            event_raw = (
                (row.get(headers["event"]) or "").strip().lower()
                if "event" in headers
                else "lock"
            )
            if event_raw not in ("unlock", "break", "pause", "temp_unlock"):
                continue
            label = (row.get(headers["submissive"]) or "").strip()
            target = _resolve_sub_for_csv(db, dynamic_id, label, enrolled)
            if target is None:
                raise ValueError(f"Unknown submissive “{label}”")
            started_at = as_naive_utc(_parse_csv_datetime(row.get(headers["started_at"]) or ""))
            ended_at = as_naive_utc(_parse_csv_datetime(row.get(headers["ended_at"]) or ""))
            if started_at is None or ended_at is None or ended_at <= started_at:
                raise ValueError("ended_at must be after started_at")
            note = (row.get(headers.get("note", "note")) or "").strip()[:500]
            tags_raw = (row.get(headers.get("tags", "tags")) or "").strip()
            tags = [t.strip() for t in tags_raw.replace(";", ",").split(",") if t.strip()]
            reason = tags[0] if tags else "Temporary unlock"
            lockup = (
                db.query(ChastityLockup)
                .filter(
                    ChastityLockup.dynamic_id == dynamic_id,
                    ChastityLockup.for_membership_id == target.id,
                    ChastityLockup.started_at <= started_at,
                    ChastityLockup.ended_at.isnot(None),
                    ChastityLockup.ended_at >= ended_at,
                )
                .order_by(ChastityLockup.started_at.desc())
                .first()
            )
            if lockup is None:
                raise ValueError(
                    "No lock period covers this unlock — add a lock row first "
                    f"({started_at.isoformat()}–{ended_at.isoformat()})"
                )
            # Prefer emergency_sleep / emergency_hygiene when tags match; else other.
            break_type = ChastityBreakType.emergency_other
            reason_l = reason.lower()
            if "sleep" in reason_l:
                break_type = ChastityBreakType.emergency_sleep
            elif "hygiene" in reason_l:
                break_type = ChastityBreakType.emergency_hygiene
            elif "discomfort" in reason_l:
                break_type = ChastityBreakType.emergency_discomfort
            elif "medical" in reason_l:
                break_type = ChastityBreakType.emergency_medical
            if reason not in tags:
                tags = [reason, *tags]
            db.add(
                ChastityBreak(
                    lockup_id=lockup.id,
                    break_type=break_type,
                    break_reason=reason,
                    started_at=started_at,
                    ended_at=ended_at,
                    note=note,
                    tags=tags_to_string(tags),
                    created_by_membership_id=membership.id,
                )
            )
            dynamic = db.get(Dynamic, dynamic_id)
            if dynamic is not None:
                merge_chastity_tag_presets(dynamic, tags)
            created_unlocks += 1
        except HTTPException as exc:
            errors.append(f"Row {idx}: {exc.detail}")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Row {idx}: {exc}")

    created = created_locks + created_unlocks
    if created:
        post_system_event(
            db,
            dynamic_id,
            membership,
            f"imported {created_locks} lock period(s) and {created_unlocks} unlock(s) from CSV",
        )
        db.commit()
    elif errors:
        db.rollback()

    return {
        "created": created,
        "created_locks": created_locks,
        "created_unlocks": created_unlocks,
        "error_count": len(errors),
        "errors": errors[:25],
    }


@router.patch("/{dynamic_id}/chastity/{lockup_id}/end", response_model=ChastityLockupOut)
def end_lockup(
    dynamic_id: str,
    lockup_id: str,
    payload: ChastityLockupEnd,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastityLockupOut:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    from ..services.client_events import (
        clean_client_event_id,
        incoming_is_older,
        remember_client_event,
        remembered_resource_id,
        stamp_updated_at,
    )

    lockup = _load_lockup(db, dynamic_id, lockup_id)
    cid = clean_client_event_id(payload.client_event_id)
    prior_id = remembered_resource_id(db, dynamic_id, cid)
    if prior_id:
        return _lockup_out(_load_lockup(db, dynamic_id, prior_id), _membership_map(db, dynamic_id))
    if lockup.status != LockupStatus.active:
        newer = payload.updated_at is not None and not incoming_is_older(lockup.updated_at, payload.updated_at)
        if newer:
            lockup.ended_at = payload.ended_at or lockup.ended_at
            if payload.release_notes.strip():
                lockup.release_notes = payload.release_notes.strip()
            lockup.ended_kind = payload.ended_kind
            lockup.updated_at = stamp_updated_at(lockup.updated_at, payload.updated_at)
        remember_client_event(
            db,
            dynamic_id=dynamic_id,
            client_event_id=cid,
            kind="chastity_end",
            resource_id=lockup.id,
            updated_at=lockup.updated_at,
        )
        db.commit()
        return _lockup_out(_load_lockup(db, dynamic_id, lockup.id), _membership_map(db, dynamic_id))

    dynamic = db.get(Dynamic, dynamic_id)
    if dynamic is not None:
        from ..services.feelings import feelings_status, has_recent_context_checkin

        status_info = feelings_status(db, dynamic_id, membership, dynamic)
        if status_info.get("hard_gate_active") and not has_recent_context_checkin(
            db, dynamic_id, membership.id, "after_play", within_hours=12
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Log feelings (after play) on the Feelings wheel before ending lockup",
            )

    brk = active_break(lockup)
    ended_at = payload.ended_at or datetime.utcnow()
    if brk and brk.ended_at is None:
        brk.ended_at = ended_at

    lockup.status = LockupStatus.ended
    lockup.ended_at = ended_at
    lockup.ended_by_membership_id = membership.id
    lockup.release_notes = payload.release_notes.strip()
    lockup.ended_kind = payload.ended_kind
    lockup.timer_notified_at = None
    if payload.tags is not None:
        existing = tags_to_list(getattr(lockup, "tags", "") or "")
        merged = list(dict.fromkeys([*existing, *payload.tags]))
        lockup.tags = tags_to_string(merged)
        if dynamic is not None:
            merge_chastity_tag_presets(dynamic, payload.tags)
    sub = db.get(Membership, lockup.for_membership_id)
    sub_name = sub.display_name if sub else "partner"
    from ..services.chat_events import post_activity_event

    post_activity_event(
        db,
        dynamic_id=dynamic_id,
        actor=membership,
        action="lockup_ended",
        text=f"ended chastity lockup for {sub_name}",
        path=f"/dynamic/{dynamic_id}/chastity",
        link_label="Open chastity",
        subject_membership_id=lockup.for_membership_id,
    )
    lockup.updated_at = stamp_updated_at(lockup.updated_at, payload.updated_at)
    remember_client_event(
        db,
        dynamic_id=dynamic_id,
        client_event_id=cid,
        kind="chastity_end",
        resource_id=lockup.id,
        updated_at=lockup.updated_at,
    )
    db.commit()
    lockup = _load_lockup(db, dynamic_id, lockup.id)
    return _lockup_out(lockup, _membership_map(db, dynamic_id))


@router.delete("/{dynamic_id}/chastity/{lockup_id}", status_code=status.HTTP_204_NO_CONTENT)
def cancel_lockup(
    dynamic_id: str,
    lockup_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    lockup = _load_lockup(db, dynamic_id, lockup_id)
    _remove_lockup(db, dynamic_id, lockup, membership)
    db.commit()


@router.patch("/{dynamic_id}/chastity/{lockup_id}/note", response_model=ChastityLockupOut)
def update_lockup_note(
    dynamic_id: str,
    lockup_id: str,
    payload: ChastityLockupNoteUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastityLockupOut:
    require_chastity_feature(db, dynamic_id)
    get_membership(dynamic_id, user, db)
    lockup = _load_lockup(db, dynamic_id, lockup_id)
    lockup.device_notes = payload.note.strip()
    db.commit()
    lockup = _load_lockup(db, dynamic_id, lockup.id)
    return _lockup_out(lockup, _membership_map(db, dynamic_id))


def _clip_sleep_or_reject(lockup: ChastityLockup, started_at: datetime, ended_at: datetime | None):
    from ..services.chastity import as_naive_utc, clip_break_to_lockup

    started, ended = clip_break_to_lockup(lockup, started_at, ended_at)
    if ended is not None and started is not None and ended <= started:
        lock_end = as_naive_utc(lockup.ended_at)
        detail = "This sleep window is outside the lockup."
        if lock_end is not None:
            detail = f"This sleep window is outside the lockup, which ended at {lock_end.isoformat()}Z."
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)
    return started, ended


@router.post(
    "/{dynamic_id}/chastity/{lockup_id}/break",
    response_model=ChastityLockupOut,
    status_code=status.HTTP_201_CREATED,
)
def create_break(
    dynamic_id: str,
    lockup_id: str,
    payload: ChastityBreakCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastityLockupOut:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    from ..services.client_events import (
        clean_client_event_id,
        incoming_is_older,
        remember_client_event,
        remembered_resource_id,
        stamp_updated_at,
    )

    lockup = _load_lockup(db, dynamic_id, lockup_id)
    cid = clean_client_event_id(payload.client_event_id)
    prior_id = remembered_resource_id(db, dynamic_id, cid)
    if prior_id:
        return _lockup_out(_load_lockup(db, dynamic_id, prior_id), _membership_map(db, dynamic_id))
    if lockup.status != LockupStatus.active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Lockup is not active")
    if active_break(lockup):
        if incoming_is_older(lockup.updated_at, payload.updated_at):
            remember_client_event(
                db,
                dynamic_id=dynamic_id,
                client_event_id=cid,
                kind="chastity_break",
                resource_id=lockup.id,
                updated_at=lockup.updated_at,
            )
            db.commit()
            return _lockup_out(_load_lockup(db, dynamic_id, lockup.id), _membership_map(db, dynamic_id))
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A break is already active")

    break_type = _parse_break_type(payload.break_type)
    target = db.get(Membership, lockup.for_membership_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid partner")

    reason = payload.break_reason.strip() or BREAK_TYPE_LABELS.get(break_type.value, break_type.value)
    tag_list = [t for t in (payload.tags or []) if str(t).strip()]
    if not sub_may_log_break(
        is_dominant_member=is_dominant(membership),
        is_subject=membership.id == target.id,
        break_type=break_type,
        reason=reason,
        tags=tag_list,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the keyholder can authorize this unlock. Sleep unlocks can be logged by the locked sub.",
        )
    started_at = payload.started_at or datetime.utcnow()
    ended_at = payload.ended_at
    from ..services.chastity import is_sleep_break, validate_break_times

    if is_sleep_break(break_type, reason, tag_list):
        started_at, ended_at = _clip_sleep_or_reject(lockup, started_at, ended_at)
    validate_break_times(lockup, started_at=started_at, ended_at=ended_at)
    if reason and reason not in tag_list:
        tag_list = [reason, *tag_list]
    brk = ChastityBreak(
        lockup_id=lockup.id,
        break_type=break_type,
        break_reason=reason,
        started_at=started_at,
        ended_at=ended_at,
        note=payload.note.strip(),
        tags=tags_to_string(tag_list),
        created_by_membership_id=membership.id,
    )
    db.add(brk)
    db.flush()
    if is_sleep_break(break_type, reason, tag_list):
        from ..services.sleep_defaults import record_sleep_break_night

        record_sleep_break_night(db, lockup, brk, source="manual")
    dynamic = db.get(Dynamic, dynamic_id)
    if dynamic is not None:
        merge_chastity_tag_presets(dynamic, tag_list)
    post_system_event(
        db,
        dynamic_id,
        membership,
        f"started chastity break ({reason}) for {target.display_name}",
    )
    lockup.updated_at = stamp_updated_at(lockup.updated_at, payload.updated_at)
    remember_client_event(
        db,
        dynamic_id=dynamic_id,
        client_event_id=cid,
        kind="chastity_break",
        resource_id=lockup.id,
        updated_at=lockup.updated_at,
    )
    db.commit()
    lockup = _load_lockup(db, dynamic_id, lockup.id)
    return _lockup_out(lockup, _membership_map(db, dynamic_id))


@router.post(
    "/{dynamic_id}/chastity/{lockup_id}/breaks/historical",
    response_model=ChastityLockupOut,
    status_code=status.HTTP_201_CREATED,
)
def create_historical_break(
    dynamic_id: str,
    lockup_id: str,
    payload: ChastityBreakCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastityLockupOut:
    """Add a finished break on an active or ended lockup, inside the lockup window."""
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    lockup = _load_lockup(db, dynamic_id, lockup_id)
    if payload.started_at is None or payload.ended_at is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Historical breaks need a start and an end.",
        )
    break_type = _parse_break_type(payload.break_type)
    target = db.get(Membership, lockup.for_membership_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid partner")
    reason = payload.break_reason.strip() or BREAK_TYPE_LABELS.get(break_type.value, break_type.value)
    tag_list = [t for t in (payload.tags or []) if str(t).strip()]
    if not sub_may_log_break(
        is_dominant_member=is_dominant(membership),
        is_subject=membership.id == target.id,
        break_type=break_type,
        reason=reason,
        tags=tag_list,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the keyholder can authorize this unlock. Sleep unlocks can be logged by the locked sub.",
        )
    from ..services.chastity import is_sleep_break, validate_break_times

    started_at = payload.started_at
    ended_at = payload.ended_at
    if is_sleep_break(break_type, reason, tag_list):
        started_at, ended_at = _clip_sleep_or_reject(lockup, started_at, ended_at)
    validate_break_times(lockup, started_at=started_at, ended_at=ended_at)
    if reason and reason not in tag_list:
        tag_list = [reason, *tag_list]
    brk = ChastityBreak(
        lockup_id=lockup.id,
        break_type=break_type,
        break_reason=reason,
        started_at=started_at,
        ended_at=ended_at,
        note=payload.note.strip(),
        tags=tags_to_string(tag_list),
        created_by_membership_id=membership.id,
    )
    db.add(brk)
    db.flush()
    if is_sleep_break(break_type, reason, tag_list):
        from ..services.sleep_defaults import record_sleep_break_night

        record_sleep_break_night(db, lockup, brk, source="manual")
    post_system_event(
        db,
        dynamic_id,
        membership,
        f"logged a past chastity break ({reason}) for {target.display_name}",
    )
    db.commit()
    lockup = _load_lockup(db, dynamic_id, lockup.id)
    return _lockup_out(lockup, _membership_map(db, dynamic_id))


@router.patch(
    "/{dynamic_id}/chastity/{lockup_id}/break/{break_id}/finish",
    response_model=ChastityLockupOut,
)
def finish_break(
    dynamic_id: str,
    lockup_id: str,
    break_id: str,
    payload: ChastityBreakFinish,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastityLockupOut:
    from ..services.client_events import (
        clean_client_event_id,
        incoming_is_older,
        remember_client_event,
        remembered_resource_id,
        stamp_updated_at,
    )

    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    lockup = _load_lockup(db, dynamic_id, lockup_id)
    cid = clean_client_event_id(payload.client_event_id)
    prior_id = remembered_resource_id(db, dynamic_id, cid)
    if prior_id:
        return _lockup_out(_load_lockup(db, dynamic_id, prior_id), _membership_map(db, dynamic_id))
    brk = next((b for b in lockup.breaks if b.id == break_id), None)
    if brk is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Break not found")
    if brk.ended_at is not None:
        if incoming_is_older(lockup.updated_at, payload.updated_at) or payload.updated_at is None:
            remember_client_event(
                db,
                dynamic_id=dynamic_id,
                client_event_id=cid,
                kind="chastity_relock",
                resource_id=lockup.id,
                updated_at=lockup.updated_at,
            )
            db.commit()
            return _lockup_out(_load_lockup(db, dynamic_id, lockup.id), _membership_map(db, dynamic_id))
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Break is already finished")

    target = db.get(Membership, lockup.for_membership_id)
    if not is_dominant(membership) and (target is None or membership.id != target.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed to finish this break")

    brk.ended_at = payload.ended_at or datetime.utcnow()
    from ..services.chastity import validate_break_times

    validate_break_times(lockup, started_at=brk.started_at, ended_at=brk.ended_at)
    from ..services.chastity import is_sleep_break
    from ..services.tags import tags_to_list

    if is_sleep_break(brk.break_type, brk.break_reason, tags_to_list(brk.tags or "")):
        from ..services.sleep_defaults import record_sleep_break_night

        record_sleep_break_night(db, lockup, brk, source="manual")
    if payload.break_type == "full_release":
        lockup.status = LockupStatus.ended
        lockup.ended_at = brk.ended_at
        lockup.ended_by_membership_id = membership.id
        lockup.release_notes = payload.break_reason.strip() or "Full release"
        lockup.ended_kind = ChastityEndedKind.released_orgasm.value
        lockup.timer_notified_at = None
    elif payload.break_type:
        brk.break_type = _parse_break_type(payload.break_type)
        if payload.break_reason.strip():
            brk.break_reason = payload.break_reason.strip()
    sub_name = target.display_name if target else "partner"
    post_system_event(
        db,
        dynamic_id,
        membership,
        f"finished chastity break for {sub_name}",
    )
    lockup.updated_at = stamp_updated_at(lockup.updated_at, payload.updated_at)
    remember_client_event(
        db,
        dynamic_id=dynamic_id,
        client_event_id=cid,
        kind="chastity_relock",
        resource_id=lockup.id,
        updated_at=lockup.updated_at,
    )
    db.commit()
    lockup = _load_lockup(db, dynamic_id, lockup.id)
    return _lockup_out(lockup, _membership_map(db, dynamic_id))


def _apply_lockup_update(db: Session, dynamic_id: str, lockup: ChastityLockup, payload, membership: Membership) -> None:
    if lockup.status == LockupStatus.active and active_break(lockup):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Finish the active break before editing this lockup.",
        )

    new_for = getattr(payload, "for_membership_id", None)
    if new_for:
        target = db.get(Membership, new_for)
        if target is None or target.dynamic_id != dynamic_id or target.role != PartnerRole.submissive:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid partner")
        if not target.chastity_enabled:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Chastity is not enabled for that partner")
        lockup.for_membership_id = target.id

    if payload.started_at is not None:
        lockup.started_at = payload.started_at
    if payload.clear_ended_at:
        lockup.ended_at = None
        lockup.status = LockupStatus.active
        lockup.ended_by_membership_id = None
        lockup.ended_kind = ""
    elif payload.ended_at is not None:
        lockup.ended_at = payload.ended_at
        if lockup.ended_at:
            lockup.status = LockupStatus.ended
            if not (getattr(lockup, "ended_kind", "") or ""):
                lockup.ended_kind = ChastityEndedKind.unlocked.value
    if payload.planned_end_at is not None:
        lockup.planned_end_at = payload.planned_end_at
        if lockup.planned_end_at and lockup.planned_end_at > datetime.utcnow():
            lockup.timer_notified_at = None
    if payload.show_planned_end is not None:
        if not is_dominant(membership):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the keyholder can grant release-date visibility.",
            )
        lockup.show_planned_end = bool(payload.show_planned_end)
    if payload.device_notes is not None:
        lockup.device_notes = payload.device_notes.strip()
    if payload.release_notes is not None:
        lockup.release_notes = payload.release_notes.strip()
    if payload.tags is not None:
        lockup.tags = tags_to_string(payload.tags)
        dynamic = db.get(Dynamic, dynamic_id)
        if dynamic is not None:
            merge_chastity_tag_presets(dynamic, payload.tags)
    if payload.ended_kind is not None:
        lockup.ended_kind = payload.ended_kind

    if lockup.ended_at and lockup.ended_at <= lockup.started_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="End must be after start")

    from ..services.chastity import assert_no_lockup_overlap

    assert_no_lockup_overlap(
        db,
        dynamic_id=dynamic_id,
        for_membership_id=lockup.for_membership_id,
        started_at=lockup.started_at,
        ended_at=lockup.ended_at,
        exclude_id=lockup.id,
    )


def _apply_break_update(db: Session, dynamic_id: str, lockup: ChastityLockup, brk: ChastityBreak, payload, membership: Membership) -> None:
    target = db.get(Membership, lockup.for_membership_id)
    if not is_dominant(membership) and (target is None or membership.id != target.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed to edit this unlock")

    if payload.started_at is not None:
        brk.started_at = payload.started_at
    if payload.clear_ended_at:
        brk.ended_at = None
    elif payload.ended_at is not None:
        brk.ended_at = payload.ended_at
    if payload.note is not None:
        brk.note = payload.note.strip()
    if payload.break_reason is not None:
        brk.break_reason = payload.break_reason.strip()
    if payload.break_type is not None:
        brk.break_type = _parse_break_type(payload.break_type)
    if payload.tags is not None:
        brk.tags = tags_to_string(payload.tags)
        dynamic = db.get(Dynamic, dynamic_id)
        if dynamic is not None:
            merge_chastity_tag_presets(dynamic, payload.tags)

    from ..services.chastity import validate_break_times

    validate_break_times(lockup, started_at=brk.started_at, ended_at=brk.ended_at)


def _remove_lockup(db: Session, dynamic_id: str, lockup: ChastityLockup, membership: Membership) -> None:
    is_subject = membership.id == lockup.for_membership_id
    if not is_dominant(membership) and not is_subject:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not allowed to remove this lockup.",
        )

    from ..models import FeelingCheckIn
    from ..services.chat_events import post_activity_event

    subject_id = lockup.for_membership_id
    sub = db.get(Membership, subject_id)
    sub_name = sub.display_name if sub else "partner"
    started = lockup.started_at
    when = started.strftime("%Y-%m-%d %H:%M") if started else ""

    db.query(FeelingCheckIn).filter(FeelingCheckIn.chastity_lockup_id == lockup.id).update(
        {FeelingCheckIn.chastity_lockup_id: None},
        synchronize_session=False,
    )
    db.query(ChastityBreak).filter(ChastityBreak.lockup_id == lockup.id).delete(
        synchronize_session=False
    )
    db.delete(lockup)

    if not is_dominant(membership):
        post_activity_event(
            db,
            dynamic_id=dynamic_id,
            actor=membership,
            action="lockup_deleted",
            text=f"{sub_name} deleted a lockup period{f' · {when}' if when else ''}",
            path=f"/dynamic/{dynamic_id}/chastity",
            link_label="Open chastity",
            subject_membership_id=subject_id,
        )


def _remove_break(db: Session, dynamic_id: str, lockup: ChastityLockup, brk: ChastityBreak, membership: Membership) -> None:
    dynamic = db.get(Dynamic, dynamic_id)
    allow_sub = bool(getattr(dynamic, "chastity_sub_can_delete_breaks", True)) if dynamic else True
    is_subject = membership.id == lockup.for_membership_id
    if not is_dominant(membership):
        if not is_subject:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not allowed to delete this unlock entry.",
            )
        if not allow_sub:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Keyholder has disallowed deleting temporary unlock logs.",
            )

    reason = (brk.break_reason or "temporary unlock").strip()
    started = brk.started_at
    from ..services.chastity import is_sleep_break
    from ..services.tags import tags_to_list

    sleep_break = is_sleep_break(brk.break_type, brk.break_reason, tags_to_list(brk.tags or ""))
    sleep_night = None
    if sleep_break:
        from ..services.sleep_defaults import membership_zone, night_date_for_span

        subject = db.get(Membership, lockup.for_membership_id)
        if subject is not None:
            sleep_night = night_date_for_span(
                brk.started_at, brk.ended_at, membership_zone(db, subject)
            ).isoformat()
    db.delete(brk)
    if sleep_break and sleep_night:
        from ..services.sleep_defaults import upsert_sleep_night

        upsert_sleep_night(
            db,
            dynamic_id=dynamic_id,
            membership_id=lockup.for_membership_id,
            night_date=sleep_night,
            status="locked",
            source="manual",
            lockup_id=lockup.id,
            break_id=None,
        )
    if not is_dominant(membership):
        from ..services.chat_events import post_activity_event

        sub = db.get(Membership, lockup.for_membership_id)
        sub_name = sub.display_name if sub else "partner"
        when = started.strftime("%Y-%m-%d %H:%M") if started else ""
        post_activity_event(
            db,
            dynamic_id=dynamic_id,
            actor=membership,
            action="temp_unlock_deleted",
            text=f"{sub_name} deleted a temporary unlock log ({reason}{f' · {when}' if when else ''})",
            path=f"/dynamic/{dynamic_id}/chastity",
            link_label="Open chastity",
            subject_membership_id=lockup.for_membership_id,
        )


def _apply_chastity_bulk(db: Session, dynamic_id: str, membership: Membership, payload: ChastityBulkIn) -> ChastityBulkOut:
    if not payload.updates and not payload.deletes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Nothing to save")
    deleted_ids = {item for item in payload.deletes if item}
    for lockup_id in deleted_ids:
        lockup = _load_lockup(db, dynamic_id, lockup_id)
        _remove_lockup(db, dynamic_id, lockup, membership)
    updated = 0
    for item in payload.updates:
        if item.id in deleted_ids:
            continue
        lockup = _load_lockup(db, dynamic_id, item.id)
        for break_id in item.delete_breaks:
            brk = next((b for b in lockup.breaks if b.id == break_id), None)
            if brk is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Break not found")
            _remove_break(db, dynamic_id, lockup, brk, membership)
        db.flush()
        lockup = _load_lockup(db, dynamic_id, item.id)
        _apply_lockup_update(db, dynamic_id, lockup, item, membership)
        for br_payload in item.breaks:
            brk = next((b for b in lockup.breaks if b.id == br_payload.id), None)
            if brk is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Break not found")
            _apply_break_update(db, dynamic_id, lockup, brk, br_payload, membership)
        updated += 1
    from ..services.chastity_orgasm_repair import repair_missed_orgasm_releases

    db.flush()
    repair_missed_orgasm_releases(db, dynamic_id)
    db.commit()
    return ChastityBulkOut(updated=updated, deleted=len(deleted_ids))


@router.patch("/{dynamic_id}/chastity/bulk", response_model=ChastityBulkOut)
def bulk_update_lockups(
    dynamic_id: str,
    payload: ChastityBulkIn,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastityBulkOut:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    return _apply_chastity_bulk(db, dynamic_id, membership, payload)


@router.patch("/{dynamic_id}/chastity/{lockup_id}", response_model=ChastityLockupOut)
def update_lockup(
    dynamic_id: str,
    lockup_id: str,
    payload: ChastityLockupUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastityLockupOut:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    lockup = _load_lockup(db, dynamic_id, lockup_id)
    _apply_lockup_update(db, dynamic_id, lockup, payload, membership)
    db.commit()
    lockup = _load_lockup(db, dynamic_id, lockup.id)
    return _lockup_out(lockup, _membership_map(db, dynamic_id))


@router.patch(
    "/{dynamic_id}/chastity/{lockup_id}/timer/extend",
    response_model=ChastityLockupOut,
)
def extend_lock_timer(
    dynamic_id: str,
    lockup_id: str,
    payload: ChastityTimerExtend,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastityLockupOut:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    if not is_dominant(membership):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the keyholder can extend the lock timer.",
        )
    lockup = _load_lockup(db, dynamic_id, lockup_id)
    if lockup.status != LockupStatus.active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Lockup is not active")
    now = datetime.utcnow()
    base = lockup.planned_end_at or now
    if base < now:
        base = now
    from datetime import timedelta

    lockup.planned_end_at = base + timedelta(hours=payload.hours)
    lockup.timer_notified_at = None
    sub = db.get(Membership, lockup.for_membership_id)
    sub_name = sub.display_name if sub else "partner"
    post_system_event(
        db,
        dynamic_id,
        membership,
        f"extended chastity lock timer for {sub_name} by {payload.hours}h",
    )
    db.commit()
    lockup = _load_lockup(db, dynamic_id, lockup.id)
    return _lockup_out(lockup, _membership_map(db, dynamic_id))


@router.patch(
    "/{dynamic_id}/chastity/{lockup_id}/timer/release",
    response_model=ChastityLockupOut,
)
def confirm_timer_release(
    dynamic_id: str,
    lockup_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastityLockupOut:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    if not is_dominant(membership):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the keyholder can confirm a timer release.",
        )
    lockup = _load_lockup(db, dynamic_id, lockup_id)
    if lockup.status != LockupStatus.active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Lockup is not active")
    if not lockup.planned_end_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No planned end timer set")
    ended_at = datetime.utcnow()
    lockup.status = LockupStatus.ended
    lockup.ended_at = ended_at
    lockup.ended_by_membership_id = membership.id
    lockup.ended_kind = ChastityEndedKind.released_timer.value
    lockup.timer_notified_at = None
    brk = active_break(lockup)
    if brk and brk.ended_at is None:
        brk.ended_at = ended_at
    if not (lockup.release_notes or "").strip():
        lockup.release_notes = "Released when lock timer completed"
    sub = db.get(Membership, lockup.for_membership_id)
    sub_name = sub.display_name if sub else "partner"
    from ..services.chat_events import post_activity_event

    post_activity_event(
        db,
        dynamic_id=dynamic_id,
        actor=membership,
        action="lockup_ended",
        text=f"confirmed timer release for {sub_name}",
        path=f"/dynamic/{dynamic_id}/chastity",
        link_label="Open chastity",
        subject_membership_id=lockup.for_membership_id,
    )
    db.commit()
    lockup = _load_lockup(db, dynamic_id, lockup.id)
    return _lockup_out(lockup, _membership_map(db, dynamic_id))


@router.delete(
    "/{dynamic_id}/chastity/{lockup_id}/break/{break_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_break(
    dynamic_id: str,
    lockup_id: str,
    break_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    lockup = _load_lockup(db, dynamic_id, lockup_id)
    brk = next((b for b in lockup.breaks if b.id == break_id), None)
    if brk is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Break not found")
    _remove_break(db, dynamic_id, lockup, brk, membership)
    db.commit()


@router.patch(
    "/{dynamic_id}/chastity/{lockup_id}/break/{break_id}",
    response_model=ChastityLockupOut,
)
def update_break(
    dynamic_id: str,
    lockup_id: str,
    break_id: str,
    payload: ChastityBreakUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastityLockupOut:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    lockup = _load_lockup(db, dynamic_id, lockup_id)
    brk = next((b for b in lockup.breaks if b.id == break_id), None)
    if brk is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Break not found")
    _apply_break_update(db, dynamic_id, lockup, brk, payload, membership)
    db.commit()
    lockup = _load_lockup(db, dynamic_id, lockup.id)
    return _lockup_out(lockup, _membership_map(db, dynamic_id))


def _proposal_out(proposal: ChastityLimitProposal, memberships: dict[str, Membership]) -> ChastityLimitProposalOut:
    for_member = memberships.get(proposal.for_membership_id)
    proposer = memberships.get(proposal.proposed_by_membership_id)
    return ChastityLimitProposalOut(
        id=proposal.id,
        for_display_name=for_member.display_name if for_member else "Partner",
        proposed_max_hours=proposal.proposed_max_hours,
        rationale=proposal.rationale,
        status=proposal.status.value,
        proposed_by_display_name=proposer.display_name if proposer else "Partner",
        created_at=proposal.created_at,
        reviewed_at=proposal.reviewed_at,
    )


@router.get("/{dynamic_id}/chastity/limit-proposals", response_model=list[ChastityLimitProposalOut])
def list_limit_proposals(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[ChastityLimitProposalOut]:
    require_chastity_feature(db, dynamic_id)
    get_membership(dynamic_id, user, db)
    memberships = _membership_map(db, dynamic_id)
    proposals = (
        db.query(ChastityLimitProposal)
        .filter(ChastityLimitProposal.dynamic_id == dynamic_id)
        .order_by(ChastityLimitProposal.created_at.desc())
        .limit(50)
        .all()
    )
    return [_proposal_out(p, memberships) for p in proposals]


@router.post(
    "/{dynamic_id}/chastity/limit-proposals",
    response_model=ChastityLimitProposalOut,
    status_code=status.HTTP_201_CREATED,
)
def create_limit_proposal(
    dynamic_id: str,
    payload: ChastityLimitProposalCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastityLimitProposalOut:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    target = (
        db.query(Membership)
        .filter(
            Membership.id == payload.for_membership_id,
            Membership.dynamic_id == dynamic_id,
        )
        .first()
    )
    if target is None or target.role != PartnerRole.submissive:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid submissive")

    if not is_dominant(membership) and membership.id != target.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only propose limits for yourself.",
        )

    allowed_hours = {preset["hours"] for preset in MAX_LOCK_PRESETS if preset["hours"] is not None}
    if payload.proposed_max_hours not in allowed_hours:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid max lock time")

    pending = (
        db.query(ChastityLimitProposal)
        .filter(
            ChastityLimitProposal.dynamic_id == dynamic_id,
            ChastityLimitProposal.for_membership_id == target.id,
            ChastityLimitProposal.status == ProposalStatus.pending,
        )
        .first()
    )
    if pending:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A limit proposal is already pending for this submissive.",
        )

    proposal = ChastityLimitProposal(
        dynamic_id=dynamic_id,
        for_membership_id=target.id,
        proposed_max_hours=payload.proposed_max_hours,
        rationale=payload.rationale.strip(),
        proposed_by_membership_id=membership.id,
    )
    db.add(proposal)
    post_system_event(
        db,
        dynamic_id,
        membership,
        f"proposed chastity max lock time ({payload.proposed_max_hours}h) for {target.display_name}",
    )
    db.commit()
    db.refresh(proposal)
    return _proposal_out(proposal, _membership_map(db, dynamic_id))


@router.post(
    "/{dynamic_id}/chastity/limit-proposals/{proposal_id}/approve",
    response_model=ChastityLimitProposalOut,
)
def approve_limit_proposal(
    dynamic_id: str,
    proposal_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastityLimitProposalOut:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    if not is_dominant(membership):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the dominant can approve limit proposals.",
        )
    proposal = (
        db.query(ChastityLimitProposal)
        .filter(
            ChastityLimitProposal.id == proposal_id,
            ChastityLimitProposal.dynamic_id == dynamic_id,
        )
        .first()
    )
    if proposal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proposal not found")
    if proposal.status != ProposalStatus.pending:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Proposal is not pending")

    target = db.get(Membership, proposal.for_membership_id)
    if target:
        target.chastity_max_lock_hours = proposal.proposed_max_hours
    proposal.status = ProposalStatus.approved
    proposal.reviewed_by_membership_id = membership.id
    proposal.reviewed_at = datetime.utcnow()
    sub_name = target.display_name if target else "partner"
    post_system_event(
        db,
        dynamic_id,
        membership,
        f"approved chastity max lock time ({proposal.proposed_max_hours}h) for {sub_name}",
    )
    db.commit()
    db.refresh(proposal)
    return _proposal_out(proposal, _membership_map(db, dynamic_id))


@router.post(
    "/{dynamic_id}/chastity/limit-proposals/{proposal_id}/reject",
    response_model=ChastityLimitProposalOut,
)
def reject_limit_proposal(
    dynamic_id: str,
    proposal_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChastityLimitProposalOut:
    require_chastity_feature(db, dynamic_id)
    membership = get_membership(dynamic_id, user, db)
    if not is_dominant(membership):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the dominant can reject limit proposals.",
        )
    proposal = (
        db.query(ChastityLimitProposal)
        .filter(
            ChastityLimitProposal.id == proposal_id,
            ChastityLimitProposal.dynamic_id == dynamic_id,
        )
        .first()
    )
    if proposal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proposal not found")
    if proposal.status != ProposalStatus.pending:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Proposal is not pending")

    proposal.status = ProposalStatus.rejected
    proposal.reviewed_by_membership_id = membership.id
    proposal.reviewed_at = datetime.utcnow()
    db.commit()
    db.refresh(proposal)
    return _proposal_out(proposal, _membership_map(db, dynamic_id))
