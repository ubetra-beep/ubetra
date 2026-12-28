from datetime import datetime, timedelta
import csv
import io
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import Response

from sqlalchemy.orm import Session, joinedload

from ..auth import get_current_user, get_membership

from ..database import get_db

from ..models import (
    ChastityEndedKind,
    Dynamic,
    LockupStatus,
    Membership,
    OrgEventType,
    OrgTrackingEntry,
    OrgTrackingOrgasm,
    PartnerRole,
    User,
)

from ..schemas import (
    OrgasmDetailCreate,
    OrgTrackingEntryCreate,
    OrgTrackingEntryOut,
    OrgTrackingBulkIn,
    OrgTrackingBulkOut,
    OrgTrackingEntryUpdate,
    OrgTrackingPrefsOut,
    OrgTrackingPrefsUpdate,
    OrgTrackingStatsOut,
)

from ..services.tags import tags_to_list, tags_to_string

from ..services.chat_events import post_activity_event, post_system_event

from ..services.tracking_events import (
    counts_as_full_orgasm,
    entry_orgasm_tag_lists,
    has_denial_tag,
    has_full_orgasm_tag,
    dynamic_has_ruined_orgasm,
    has_ruined_orgasm_tag,
    is_orgasm_event,
    is_play_event,
)
from ..services.chastity_release import event_goal_kind, maybe_relock_after_orgasm, orgasm_end_kind

from ..services.feelings import feelings_status, has_recent_context_checkin

from ..services.tracking import recent_orgasm_glance
from ..services.tracking_calendar import build_tracking_calendar

from ..services.org_tracking_prefs import prefs_for_dynamic, serialize_org_tracking_prefs

from ..services.settings_policy import can_manage_settings, is_dominant

from ..timeutil import as_naive_utc

router = APIRouter(prefix="/dynamics", tags=["org-tracking"])

def _entry_orgasm_tags(entry: OrgTrackingEntry) -> list[str]:
    orgasm_tags: list[str] = []
    for row in entry.orgasms or []:
        orgasm_tags.extend(tags_to_list(getattr(row, "tags", "") or ""))
    orgasm_tags.extend(tags_to_list(entry.tags or ""))
    return orgasm_tags


def _maybe_release_lockup_for_full_orgasm(
    db: Session,
    *,
    dynamic_id: str,
    membership: Membership,
    target: Membership,
    entry: OrgTrackingEntry,
) -> None:
    """End a lockup for a full orgasm, or a ruined orgasm that is also cheated."""
    if entry.event_type not in (OrgEventType.orgasm, OrgEventType.both):
        return
    orgasm_tags = _entry_orgasm_tags(entry)
    end_kind = orgasm_end_kind(orgasm_tags)
    if end_kind is None:
        return

    from ..services.chastity import active_break, active_lockup

    ended_at = entry.occurred_at or datetime.utcnow()
    lockup = active_lockup(db, dynamic_id, target.id)
    if lockup is None:
        # Cover lockup that overlaps the orgasm time (already ended wrongly, or race)
        from ..models import ChastityLockup

        lockup = (
            db.query(ChastityLockup)
            .filter(
                ChastityLockup.dynamic_id == dynamic_id,
                ChastityLockup.for_membership_id == target.id,
                ChastityLockup.started_at <= ended_at,
            )
            .order_by(ChastityLockup.started_at.desc())
            .first()
        )
        if lockup is None:
            return
        if lockup.ended_at is not None and lockup.ended_at < ended_at:
            return
        if (getattr(lockup, "ended_kind", "") or "") in (
            ChastityEndedKind.released_orgasm.value,
            ChastityEndedKind.cheated_orgasm.value,
            ChastityEndedKind.released_timer.value,
        ):
            return

    brk = active_break(lockup)
    if brk and brk.ended_at is None:
        brk.ended_at = ended_at
    # Also close any break that was still open past the orgasm
    for open_brk in lockup.breaks or []:
        if open_brk.ended_at is None:
            open_brk.ended_at = ended_at
        elif open_brk.started_at <= ended_at < open_brk.ended_at:
            open_brk.ended_at = ended_at

    lockup.status = LockupStatus.ended
    lockup.ended_at = ended_at
    lockup.ended_by_membership_id = membership.id
    lockup.ended_kind = end_kind
    lockup.timer_notified_at = None
    gift_kind = event_goal_kind(orgasm_tags)
    if gift_kind:
        from ..services.chastity_goals import goal_unmet_for_event

        dynamic = db.get(Dynamic, dynamic_id)
        if dynamic is not None:
            lockup.goal_unmet = goal_unmet_for_event(db, dynamic, target.id, gift_kind)
    if not (lockup.release_notes or "").strip():
        lockup.release_notes = (
            "Cheated orgasm" if end_kind == "cheated_orgasm" else "Released with full orgasm"
        )
    label = "cheated orgasm" if end_kind == "cheated_orgasm" else "full orgasm"
    post_activity_event(
        db,
        dynamic_id=dynamic_id,
        actor=membership,
        action="lockup_ended",
        text=f"ended chastity lockup for {target.display_name} ({label})",
        path=f"/dynamic/{dynamic_id}/chastity",
        link_label="Open chastity",
        subject_membership_id=target.id,
    )
    maybe_relock_after_orgasm(db, lockup)



def _entry_out(
    entry: OrgTrackingEntry,
    memberships: dict[str, Membership],
    *,
    viewer: Membership | None = None,
    session_id: str | None = None,
    during_lockup: bool = False,
    during_own_lockup: bool = False,
    locked_partner_names: list[str] | None = None,
    session_entry_count: int = 1,
) -> OrgTrackingEntryOut:

    for_member = memberships.get(entry.for_membership_id)
    logged_by = memberships.get(entry.logged_by_membership_id)
    initiated = memberships.get(getattr(entry, "initiated_by_membership_id", None) or "")

    notes = entry.notes or ""
    notes_hidden = False
    if getattr(entry, "notes_private", False) and notes:
        can_see = False
        if viewer is not None:
            can_see = viewer.id in (
                entry.logged_by_membership_id,
                entry.for_membership_id,
            ) or is_dominant(viewer)
        if not can_see:
            notes = ""
            notes_hidden = True

    return OrgTrackingEntryOut(
        id=entry.id,
        for_membership_id=entry.for_membership_id,
        for_display_name=for_member.display_name if for_member else "Partner",
        event_type=entry.event_type,
        notes=notes,
        tags=tags_to_list(entry.tags),
        orgasms=[
            {
                "id": row.id,
                "tags": tags_to_list(row.tags),
                "position": row.position,
            }
            for row in sorted(entry.orgasms or [], key=lambda r: r.position)
        ],
        occurred_at=entry.occurred_at,
        ended_at=entry.ended_at,
        duration_minutes=entry.duration_minutes,
        dominant_time_at=entry.dominant_time_at,
        submissive_time_at=entry.submissive_time_at,
        location=getattr(entry, "location", "") or "",
        initiated_by_membership_id=getattr(entry, "initiated_by_membership_id", None),
        initiated_by_display_name=initiated.display_name if initiated else None,
        protection=getattr(entry, "protection", "") or "",
        satisfaction=getattr(entry, "satisfaction", None),
        edging_count=getattr(entry, "edging_count", None),
        notes_private=bool(getattr(entry, "notes_private", False)),
        notes_hidden=notes_hidden,
        logged_by_display_name=logged_by.display_name if logged_by else "Partner",
        session_id=session_id,
        during_lockup=during_lockup,
        during_own_lockup=during_own_lockup,
        locked_partner_names=locked_partner_names or [],
        session_entry_count=session_entry_count,
        goal_unmet=bool(getattr(entry, "goal_unmet", False)),
    )

def _membership_map(db: Session, dynamic_id: str) -> dict[str, Membership]:

    return {m.id: m for m in db.query(Membership).filter(Membership.dynamic_id == dynamic_id).all()}

def _validate_payload(event_type: OrgEventType, orgasms: list) -> None:

    if event_type == OrgEventType.orgasm and not orgasms:

        raise HTTPException(

            status_code=status.HTTP_400_BAD_REQUEST,

            detail="Orgasm events need at least one orgasm with tags.",

        )

    if event_type == OrgEventType.no_orgasm and orgasms:

        raise HTTPException(

            status_code=status.HTTP_400_BAD_REQUEST,

            detail="No-orgasm play events cannot include orgasm rows.",

        )

def _apply_orgasms(entry: OrgTrackingEntry, orgasms: list) -> None:

    entry.orgasms.clear()

    for idx, detail in enumerate(orgasms):

        entry.orgasms.append(

            OrgTrackingOrgasm(

                tags=tags_to_string(detail.tags),

                position=idx,

            )

        )

@router.get("/{dynamic_id}/tracking/stats", response_model=OrgTrackingStatsOut)
def tracking_stats(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> OrgTrackingStatsOut:
    membership = get_membership(dynamic_id, user, db)
    memberships = db.query(Membership).filter(Membership.dynamic_id == dynamic_id).all()
    glance = recent_orgasm_glance(db, dynamic_id, memberships)
    partners = glance["partners"]
    label = glance["recent_orgasm_label"]
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    since_30 = today - timedelta(days=29)
    since_prior = today - timedelta(days=59)

    entries_60 = (
        db.query(OrgTrackingEntry)
        .options(joinedload(OrgTrackingEntry.orgasms))
        .filter(
            OrgTrackingEntry.dynamic_id == dynamic_id,
            OrgTrackingEntry.occurred_at >= since_prior,
            OrgTrackingEntry.occurred_at < today + timedelta(days=1),
        )
        .all()
    )

    def _kind(tags: list[str]) -> str:
        if has_ruined_orgasm_tag(tags) and not has_full_orgasm_tag(tags):
            return "ruined"
        if has_denial_tag(tags):
            return "denial"
        if counts_as_full_orgasm(tags):
            return "full"
        return ""

    def _stamp(entry: OrgTrackingEntry):
        occurred = entry.occurred_at
        if getattr(occurred, "tzinfo", None):
            occurred = occurred.replace(tzinfo=None)
        return occurred

    prior_full = {m.id: 0 for m in memberships}
    prior_ruined = {m.id: 0 for m in memberships}
    for entry in entries_60:
        if not is_orgasm_event(entry.event_type):
            continue
        occurred = _stamp(entry)
        if occurred is None or not (since_prior <= occurred < since_30):
            continue
        if entry.for_membership_id not in prior_full:
            continue
        for tags in entry_orgasm_tag_lists(entry):
            kind = _kind(tags)
            if kind == "full":
                prior_full[entry.for_membership_id] += 1
            elif kind == "ruined":
                prior_ruined[entry.for_membership_id] += 1

    running_full = dict(prior_full)
    running_ruined = dict(prior_ruined)
    cumulative_30d = []
    for i in range(30):
        day = since_30 + timedelta(days=i)
        day_end = day + timedelta(days=1)
        denials = {m.id: 0 for m in memberships}
        for entry in entries_60:
            if not is_orgasm_event(entry.event_type):
                continue
            occurred = _stamp(entry)
            if occurred is None or not (day <= occurred < day_end):
                continue
            if entry.for_membership_id not in running_full:
                continue
            for tags in entry_orgasm_tag_lists(entry):
                kind = _kind(tags)
                if kind == "full":
                    running_full[entry.for_membership_id] += 1
                elif kind == "ruined":
                    running_ruined[entry.for_membership_id] += 1
                elif kind == "denial":
                    denials[entry.for_membership_id] += 1
        cumulative_30d.append(
            {
                "date": day.date().isoformat(),
                "by_partner": {mid: running_full[mid] for mid in running_full},
                "ruined_by_partner": {mid: running_ruined[mid] for mid in running_ruined},
                "denials_by_partner": denials,
            }
        )

    return OrgTrackingStatsOut(
        partners=partners,
        recent_orgasm_label=label,
        cumulative_30d=cumulative_30d,
        has_ruined_orgasms=dynamic_has_ruined_orgasm(db, dynamic_id),
        you_are_dominant=is_dominant(membership),
    )


@router.get("/{dynamic_id}/tracking", response_model=list[OrgTrackingEntryOut])

def list_tracking_entries(

    dynamic_id: str,

    user: Annotated[User, Depends(get_current_user)],

    db: Annotated[Session, Depends(get_db)],

) -> list[OrgTrackingEntryOut]:

    membership = get_membership(dynamic_id, user, db)

    membership_map = _membership_map(db, dynamic_id)

    entries = (

        db.query(OrgTrackingEntry)

        .options(joinedload(OrgTrackingEntry.orgasms))

        .filter(OrgTrackingEntry.dynamic_id == dynamic_id)

        .order_by(OrgTrackingEntry.occurred_at.desc())

        .limit(200)

        .all()

    )

    return [_entry_out(entry, membership_map, viewer=membership) for entry in entries]


@router.get("/{dynamic_id}/tracking-prefs", response_model=OrgTrackingPrefsOut)
def get_tracking_prefs(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> OrgTrackingPrefsOut:
    get_membership(dynamic_id, user, db)
    dynamic = db.get(Dynamic, dynamic_id)
    if dynamic is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dynamic not found")
    data = prefs_for_dynamic(dynamic)
    return OrgTrackingPrefsOut(fields=data["fields"], metrics=data["metrics"])


@router.put("/{dynamic_id}/tracking-prefs", response_model=OrgTrackingPrefsOut)
def update_tracking_prefs(
    dynamic_id: str,
    payload: OrgTrackingPrefsUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> OrgTrackingPrefsOut:
    membership = get_membership(dynamic_id, user, db)
    dynamic = db.get(Dynamic, dynamic_id)
    if dynamic is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dynamic not found")
    if not can_manage_settings(db, membership, dynamic):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the dominant can change tracking preferences")
    current = prefs_for_dynamic(dynamic)["raw"]
    for key, val in (payload.fields or {}).items():
        if key in current["fields"]:
            current["fields"][key] = bool(val)
    for key, val in (payload.metrics or {}).items():
        if key in current["metrics"]:
            current["metrics"][key] = bool(val)
    dynamic.org_tracking_prefs = serialize_org_tracking_prefs(current)
    db.commit()
    data = prefs_for_dynamic(dynamic)
    return OrgTrackingPrefsOut(fields=data["fields"], metrics=data["metrics"])


@router.get("/{dynamic_id}/tracking-calendar")
def tracking_events_calendar(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    range: Annotated[str, Query()] = "month",
    users: Annotated[str | None, Query(description="Comma-separated membership ids")] = None,
    types: Annotated[str | None, Query(description="chastity,orgasms,feelings")] = None,
    tz: Annotated[str | None, Query(description="IANA timezone for calendar days")] = None,
    year: Annotated[int | None, Query()] = None,
    month: Annotated[int | None, Query()] = None,
) -> dict:
    """Unified Tracking hub calendar. Path avoids /tracking/{entry_id} collisions."""
    get_membership(dynamic_id, user, db)
    membership_ids = [x.strip() for x in (users or "").split(",") if x.strip()] or None
    event_types = [x.strip() for x in (types or "").split(",") if x.strip()] or None
    timezone_name = (tz or "").strip() or (getattr(user, "timezone", None) or "")
    return build_tracking_calendar(
        db,
        dynamic_id,
        range_key=range,
        membership_ids=membership_ids,
        event_types=event_types,
        timezone_name=timezone_name,
        year=year,
        month=month,
    )


@router.post(

    "/{dynamic_id}/tracking",

    response_model=OrgTrackingEntryOut,

    status_code=status.HTTP_201_CREATED,

)

def log_tracking_entry(

    dynamic_id: str,

    payload: OrgTrackingEntryCreate,

    user: Annotated[User, Depends(get_current_user)],

    db: Annotated[Session, Depends(get_db)],

) -> OrgTrackingEntryOut:

    membership = get_membership(dynamic_id, user, db)

    from ..services.client_events import clean_client_event_id, stamp_updated_at

    cid = clean_client_event_id(payload.client_event_id)
    if cid:
        prior = (
            db.query(OrgTrackingEntry)
            .options(joinedload(OrgTrackingEntry.orgasms))
            .filter(OrgTrackingEntry.client_event_id == cid)
            .first()
        )
        if prior is not None:
            if prior.dynamic_id != dynamic_id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="client_event_id belongs to another dynamic",
                )
            return _entry_out(prior, _membership_map(db, dynamic_id), viewer=membership)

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

    if payload.event_type not in (OrgEventType.orgasm, OrgEventType.no_orgasm):

        raise HTTPException(

            status_code=status.HTTP_400_BAD_REQUEST,

            detail="Use orgasm or no_orgasm event types.",

        )

    _validate_payload(payload.event_type, payload.orgasms)

    occurred_at = as_naive_utc(payload.occurred_at) or datetime.utcnow()
    ended_at = as_naive_utc(payload.ended_at)
    duration_minutes = payload.duration_minutes
    if duration_minutes is None and ended_at is not None:
        secs = (ended_at - occurred_at).total_seconds()
        if secs >= 0:
            duration_minutes = min(24 * 60, int(round(secs / 60)))

    entry = OrgTrackingEntry(

        dynamic_id=dynamic_id,

        logged_by_membership_id=membership.id,

        for_membership_id=target.id,

        event_type=payload.event_type,

        notes=payload.notes.strip(),

        tags=tags_to_string(payload.tags),

        occurred_at=occurred_at,

        ended_at=ended_at,

        duration_minutes=duration_minutes,

        dominant_time_at=None,

        submissive_time_at=None,

        location=(payload.location or "").strip()[:120],

        initiated_by_membership_id=payload.initiated_by_membership_id,

        protection=(payload.protection or "").strip()[:32],

        satisfaction=payload.satisfaction,

        edging_count=payload.edging_count,

        notes_private=bool(payload.notes_private),
        client_event_id=cid or None,
        updated_at=stamp_updated_at(None, payload.updated_at),

    )

    if payload.orgasms:

        _apply_orgasms(entry, payload.orgasms)

    db.add(entry)

    dynamic = db.get(Dynamic, dynamic_id)
    if dynamic is not None:
        status_info = feelings_status(db, dynamic_id, membership, dynamic)
        if status_info.get("hard_gate_active") and not has_recent_context_checkin(
            db, dynamic_id, membership.id, "before_play", within_hours=12
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Log feelings (before play) on the Feelings wheel first",
            )

    event_labels = {

        OrgEventType.orgasm: "orgasm",

        OrgEventType.no_orgasm: "play (no orgasm)",

    }

    label = event_labels.get(payload.event_type, str(payload.event_type))

    target_name = target.display_name

    post_activity_event(
        db,
        dynamic_id=dynamic_id,
        actor=membership,
        action="orgasm_logged" if payload.event_type == OrgEventType.orgasm else "play_logged",
        text=f"logged {label} for {target_name}",
        path=f"/dynamic/{dynamic_id}/tracking",
        link_label="Open tracking",
        subject_membership_id=target.id,
    )

    orgasm_tags = _entry_orgasm_tags(entry)
    gift_kind = event_goal_kind(orgasm_tags)
    dynamic_row = db.get(Dynamic, dynamic_id)
    if gift_kind and dynamic_row is not None:
        from ..services.chastity_goals import goal_unmet_for_event

        entry.goal_unmet = goal_unmet_for_event(db, dynamic_row, target.id, gift_kind)

    _maybe_release_lockup_for_full_orgasm(
        db,
        dynamic_id=dynamic_id,
        membership=membership,
        target=target,
        entry=entry,
    )

    if gift_kind and dynamic_row is not None:
        from ..services.chastity_goals import note_orgasm_gift
        from ..services.tracking_events import counts_as_full_orgasm, has_cheated_tag, has_ruined_orgasm_tag

        sources = [tags_to_list(row.tags) for row in (entry.orgasms or [])] or [tags_to_list(entry.tags)]
        orgasm_counts = {"full": 0, "ruin": 0, "cheated": 0}
        for row_tags in sources:
            if has_cheated_tag(row_tags):
                orgasm_counts["cheated"] += 1
            elif has_ruined_orgasm_tag(row_tags):
                orgasm_counts["ruin"] += 1
            elif counts_as_full_orgasm(row_tags):
                orgasm_counts["full"] += 1
        note_orgasm_gift(
            db,
            dynamic_row,
            sub_id=target.id,
            occurred_at=entry.occurred_at,
            tags=orgasm_tags,
            orgasm_counts=orgasm_counts,
        )

    from ..services.roulette import note_tracking_entry

    note_tracking_entry(db, dynamic_id, target, entry)

    db.commit()

    db.refresh(entry)

    return _entry_out(entry, _membership_map(db, dynamic_id), viewer=membership)

def _load_tracking_entry(db: Session, dynamic_id: str, entry_id: str) -> OrgTrackingEntry:
    entry = (
        db.query(OrgTrackingEntry)
        .options(joinedload(OrgTrackingEntry.orgasms))
        .filter(OrgTrackingEntry.id == entry_id, OrgTrackingEntry.dynamic_id == dynamic_id)
        .first()
    )
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entry not found")
    return entry


def _apply_tracking_update(db: Session, dynamic_id: str, entry: OrgTrackingEntry, payload) -> None:
    new_for = getattr(payload, "for_membership_id", None)
    if new_for:
        target = (
            db.query(Membership)
            .filter(Membership.id == new_for, Membership.dynamic_id == dynamic_id)
            .first()
        )
        if target is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid partner")
        entry.for_membership_id = target.id
    if payload.event_type is not None:
        entry.event_type = payload.event_type
    if payload.notes is not None:
        entry.notes = payload.notes.strip()
    if payload.tags is not None:
        entry.tags = tags_to_string(payload.tags)
    if payload.occurred_at is not None:
        entry.occurred_at = as_naive_utc(payload.occurred_at)
    if "ended_at" in payload.model_fields_set:
        entry.ended_at = as_naive_utc(payload.ended_at)
    if payload.duration_minutes is not None:
        entry.duration_minutes = payload.duration_minutes
    if payload.dominant_time_at is not None:
        entry.dominant_time_at = as_naive_utc(payload.dominant_time_at)
    if payload.submissive_time_at is not None:
        entry.submissive_time_at = as_naive_utc(payload.submissive_time_at)
    if payload.location is not None:
        entry.location = payload.location.strip()[:120]
    if "initiated_by_membership_id" in payload.model_fields_set:
        entry.initiated_by_membership_id = payload.initiated_by_membership_id
    if payload.protection is not None:
        entry.protection = payload.protection.strip()[:32]
    if "satisfaction" in payload.model_fields_set:
        entry.satisfaction = payload.satisfaction
    if "edging_count" in payload.model_fields_set:
        entry.edging_count = payload.edging_count
    if payload.notes_private is not None:
        entry.notes_private = bool(payload.notes_private)
    if payload.orgasms is not None:
        _validate_payload(entry.event_type, payload.orgasms)
        _apply_orgasms(entry, payload.orgasms)
    if entry.ended_at is not None and entry.occurred_at is not None and entry.ended_at < entry.occurred_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="End must be after start")


def _apply_tracking_bulk(db: Session, dynamic_id: str, payload: OrgTrackingBulkIn) -> OrgTrackingBulkOut:
    if not payload.updates and not payload.deletes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Nothing to save")
    deleted_ids = {item for item in payload.deletes if item}
    deleted = 0
    for entry_id in deleted_ids:
        entry = _load_tracking_entry(db, dynamic_id, entry_id)
        db.delete(entry)
        deleted += 1
    updated = 0
    for item in payload.updates:
        if item.id in deleted_ids:
            continue
        entry = _load_tracking_entry(db, dynamic_id, item.id)
        _apply_tracking_update(db, dynamic_id, entry, item)
        updated += 1
    from ..services.chastity_orgasm_repair import repair_missed_orgasm_releases

    db.flush()
    repair_missed_orgasm_releases(db, dynamic_id)
    db.commit()
    return OrgTrackingBulkOut(updated=updated, deleted=deleted)


@router.patch("/{dynamic_id}/tracking/bulk", response_model=OrgTrackingBulkOut)
def bulk_update_tracking(
    dynamic_id: str,
    payload: OrgTrackingBulkIn,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> OrgTrackingBulkOut:
    get_membership(dynamic_id, user, db)
    return _apply_tracking_bulk(db, dynamic_id, payload)


@router.patch("/{dynamic_id}/tracking/{entry_id}", response_model=OrgTrackingEntryOut)

def update_tracking_entry(

    dynamic_id: str,

    entry_id: str,

    payload: OrgTrackingEntryUpdate,

    user: Annotated[User, Depends(get_current_user)],

    db: Annotated[Session, Depends(get_db)],

) -> OrgTrackingEntryOut:

    membership = get_membership(dynamic_id, user, db)

    entry = (

        db.query(OrgTrackingEntry)

        .options(joinedload(OrgTrackingEntry.orgasms))

        .filter(OrgTrackingEntry.id == entry_id, OrgTrackingEntry.dynamic_id == dynamic_id)

        .first()

    )

    if entry is None:

        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entry not found")

    _apply_tracking_update(db, dynamic_id, entry, payload)

    db.commit()

    db.refresh(entry)

    return _entry_out(entry, _membership_map(db, dynamic_id), viewer=membership)

@router.delete("/{dynamic_id}/tracking/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)

def delete_tracking_entry(

    dynamic_id: str,

    entry_id: str,

    user: Annotated[User, Depends(get_current_user)],

    db: Annotated[Session, Depends(get_db)],

) -> None:

    get_membership(dynamic_id, user, db)

    entry = (

        db.query(OrgTrackingEntry)

        .filter(OrgTrackingEntry.id == entry_id, OrgTrackingEntry.dynamic_id == dynamic_id)

        .first()

    )

    if entry is None:

        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entry not found")

    db.delete(entry)

    db.commit()


HISTORICAL_CSV_HEADERS = [
    "partner",
    "event_type",
    "occurred_at",
    "ended_at",
    "notes",
    "tags",
    "orgasm_tags",
]

# Example default tags mirroring frontend ORGASM_TYPE_PRESETS / PLAY_TYPE_PRESETS
_EXAMPLE_ORGASM_TAGS = "full orgasm,handjob"
_EXAMPLE_PLAY_TAGS = "edging,massage"


def _tracking_csv_template_body(example_name: str = "Prince") -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(HISTORICAL_CSV_HEADERS)
    writer.writerow(
        [
            example_name,
            "orgasm",
            "2025-06-01T20:00:00",
            "2025-06-01T20:45:00",
            "Imported from previous app",
            "",
            _EXAMPLE_ORGASM_TAGS,
        ]
    )
    writer.writerow(
        [
            example_name,
            "no_orgasm",
            "2025-06-15T21:00:00",
            "2025-06-15T22:00:00",
            "Play session without orgasm",
            _EXAMPLE_PLAY_TAGS,
            "",
        ]
    )
    writer.writerow(
        [
            example_name,
            "orgasm",
            "2025-07-10 19:30",
            "",
            "Quick log — example tags: Full Orgasm, Ruined Orgasm, Denied, Milking, Partial-Milking, Dildo, Handjob, PiV, Finger, Oral, Vibrator, Masturbation, Cheated, Anal, Prostate",
            "",
            "ruined orgasm,oral",
        ]
    )
    return buf.getvalue()


def _parse_csv_datetime(raw: str) -> datetime | None:
    text = (raw or "").strip()
    if not text:
        return None
    for fmt in (
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
    ):
        try:
            return datetime.strptime(text.replace("Z", ""), fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def _resolve_partner_for_csv(db: Session, dynamic_id: str, label: str) -> Membership:
    memberships = db.query(Membership).filter(Membership.dynamic_id == dynamic_id).all()
    needle = (label or "").strip().lower()
    if not needle:
        raise ValueError("partner is required")
    for m in memberships:
        if m.display_name.strip().lower() == needle or m.id == label.strip():
            return m
    if len(memberships) == 1:
        return memberships[0]
    raise ValueError(f"Unknown partner “{label}”")


@router.get("/{dynamic_id}/tracking/historical/csv-template")
def download_tracking_historical_csv_template(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    membership = get_membership(dynamic_id, user, db)
    example = membership.display_name or "Partner"
    partner = (
        db.query(Membership)
        .filter(Membership.dynamic_id == dynamic_id, Membership.id != membership.id)
        .first()
    )
    if partner is not None:
        example = partner.display_name or example
    body = _tracking_csv_template_body(example)
    return Response(
        content=body,
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="ubetra-orgasm-history-template.csv"'
        },
    )


@router.get("/{dynamic_id}/tracking/historical/export-csv")
def export_tracking_history_csv(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    get_membership(dynamic_id, user, db)
    memberships = _membership_map(db, dynamic_id)
    entries = (
        db.query(OrgTrackingEntry)
        .options(joinedload(OrgTrackingEntry.orgasms))
        .filter(OrgTrackingEntry.dynamic_id == dynamic_id)
        .order_by(OrgTrackingEntry.occurred_at.asc())
        .all()
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(HISTORICAL_CSV_HEADERS)
    for entry in entries:
        partner = memberships.get(entry.for_membership_id)
        name = partner.display_name if partner else ""
        orgasm_groups = []
        for row in entry.orgasms or []:
            orgasm_groups.append(",".join(tags_to_list(row.tags or "")))
        et = entry.event_type.value if hasattr(entry.event_type, "value") else str(entry.event_type)
        writer.writerow([
            name,
            et,
            entry.occurred_at.strftime("%Y-%m-%dT%H:%M:%S") if entry.occurred_at else "",
            entry.ended_at.strftime("%Y-%m-%dT%H:%M:%S") if entry.ended_at else "",
            (entry.notes or "").replace("\n", " ").strip(),
            ",".join(tags_to_list(entry.tags or "")),
            "|".join(g for g in orgasm_groups if g),
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="ubetra-orgasm-history.csv"'},
    )


@router.post("/{dynamic_id}/tracking/historical/import-csv")
async def import_tracking_historical_csv(
    dynamic_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    file: UploadFile = File(...),
    dry_run: Annotated[bool, Query(description="Parse and validate only; do not write")] = False,
) -> dict:
    membership = get_membership(dynamic_id, user, db)
    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV must be UTF-8",
        ) from exc

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty CSV")

    field_map = {name.strip().lower(): name for name in reader.fieldnames if name}
    required = {"partner", "event_type", "occurred_at"}
    missing = required - set(field_map)
    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Missing columns: {', '.join(sorted(missing))}",
        )

    created = 0
    errors: list[str] = []
    preview_rows: list[dict] = []
    for idx, row in enumerate(reader, start=2):
        try:
            label = (row.get(field_map["partner"]) or "").strip()
            target = _resolve_partner_for_csv(db, dynamic_id, label)
            et_raw = (row.get(field_map["event_type"]) or "").strip().lower().replace(" ", "_")
            if et_raw in ("play", "no orgasm", "no-orgasm"):
                et_raw = "no_orgasm"
            if et_raw not in ("orgasm", "no_orgasm"):
                raise ValueError("event_type must be orgasm or no_orgasm")
            event_type = OrgEventType(et_raw)
            occurred_at = as_naive_utc(_parse_csv_datetime(row.get(field_map["occurred_at"]) or ""))
            if occurred_at is None:
                raise ValueError("occurred_at is required")
            ended_raw = row.get(field_map.get("ended_at", "ended_at")) if "ended_at" in field_map else ""
            ended_at = as_naive_utc(_parse_csv_datetime(ended_raw or ""))
            notes = (row.get(field_map.get("notes", "notes")) or "").strip()[:2000] if "notes" in field_map else ""
            tags_raw = (row.get(field_map.get("tags", "tags")) or "").strip() if "tags" in field_map else ""
            tags = [t.strip() for t in tags_raw.replace(";", ",").split(",") if t.strip()]
            orgasm_raw = (
                (row.get(field_map.get("orgasm_tags", "orgasm_tags")) or "").strip()
                if "orgasm_tags" in field_map
                else ""
            )
            orgasm_tag_groups = [
                [t.strip() for t in group.replace(";", ",").split(",") if t.strip()]
                for group in orgasm_raw.split("|")
                if group.strip()
            ]
            orgasms = [{"tags": group} for group in orgasm_tag_groups if group]
            if event_type == OrgEventType.orgasm and not orgasms:
                # Fall back: treat play tags column as a single orgasm if orgasm_tags empty
                if tags:
                    orgasms = [{"tags": tags}]
                    tags = []
                else:
                    raise ValueError("orgasm events need orgasm_tags (comma-separated; use | for multiple orgasms)")
            if event_type == OrgEventType.no_orgasm and orgasms:
                raise ValueError("no_orgasm events cannot include orgasm_tags")

            duration_minutes = None
            if ended_at is not None and ended_at >= occurred_at:
                secs = (ended_at - occurred_at).total_seconds()
                duration_minutes = min(24 * 60, int(round(secs / 60)))

            flat_orgasm_tags = [t for group in orgasms for t in group["tags"]]
            preview_rows.append(
                {
                    "row": idx,
                    "ok": True,
                    "partner": target.display_name,
                    "event_type": event_type.value,
                    "occurred_at": occurred_at.isoformat(sep=" ", timespec="minutes"),
                    "ended_at": ended_at.isoformat(sep=" ", timespec="minutes") if ended_at else "",
                    "notes": notes,
                    "tags": tags,
                    "orgasm_tags": flat_orgasm_tags,
                }
            )

            if dry_run:
                created += 1
                continue

            entry = OrgTrackingEntry(
                dynamic_id=dynamic_id,
                logged_by_membership_id=membership.id,
                for_membership_id=target.id,
                event_type=event_type,
                notes=notes,
                tags=tags_to_string(tags),
                occurred_at=occurred_at,
                ended_at=ended_at,
                duration_minutes=duration_minutes,
            )
            if orgasms:
                _apply_orgasms(entry, [OrgasmDetailCreate(tags=o["tags"]) for o in orgasms])
            db.add(entry)
            created += 1
        except HTTPException as exc:
            msg = f"Row {idx}: {exc.detail}"
            errors.append(msg)
            preview_rows.append({"row": idx, "ok": False, "error": str(exc.detail)})
        except Exception as exc:  # noqa: BLE001
            msg = f"Row {idx}: {exc}"
            errors.append(msg)
            preview_rows.append({"row": idx, "ok": False, "error": str(exc)})

    if dry_run:
        db.rollback()
        return {
            "dry_run": True,
            "would_create": created,
            "error_count": len(errors),
            "errors": errors[:50],
            "rows": preview_rows[:200],
        }

    if created:
        post_system_event(
            db,
            dynamic_id,
            membership,
            f"imported {created} prior tracking entr{'y' if created == 1 else 'ies'} from CSV",
        )
        db.commit()
    elif errors:
        db.rollback()

    return {
        "dry_run": False,
        "created": created,
        "error_count": len(errors),
        "errors": errors[:25],
        "ok": created > 0,
    }

