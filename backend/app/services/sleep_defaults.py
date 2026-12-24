"""Adaptive sleep-unlock / locked-sleep defaults from recent night history."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.orm import Session, joinedload

from ..models import (
    ChastityBreak,
    ChastityBreakType,
    ChastityLockup,
    ChastitySleepNight,
    Dynamic,
    Membership,
    User,
)
from .chastity import as_naive_utc, chastity_subs, clip_break_to_lockup, is_sleep_break
from .chastity_release import effective_unlock_presets
from .tags import tags_to_list, tags_to_string

WINDOW_DAYS = 21
MIN_NIGHTS = 10
AUTO_ASSIGN_DAYS = 14
MIN_LOCK_COVER_SECONDS = 2 * 3600
AUTO_SLEEP_TAG = "auto-sleep"
SLEEP_REASON = "Sleep"


def majority_sleep_default(statuses: list[str]) -> str:
    """Return unlocked or locked. Sparse history and ties keep locked sleep."""
    classified = [status for status in statuses if status in {"unlocked", "locked"}]
    if len(classified) < MIN_NIGHTS:
        return "locked"
    unlocked = sum(1 for status in classified if status == "unlocked")
    locked = len(classified) - unlocked
    if unlocked > locked:
        return "unlocked"
    return "locked"


def zone_for_name(name: str | None):
    text = (name or "").strip()
    if not text:
        return timezone.utc
    try:
        return ZoneInfo(text)
    except (ZoneInfoNotFoundError, ValueError):
        return timezone.utc


def membership_zone(db: Session, membership: Membership):
    user = db.get(User, membership.user_id)
    return zone_for_name(getattr(user, "timezone", "") if user else "")


def _parse_hhmm(value: str, fallback: str) -> tuple[int, int]:
    raw = (value or fallback).strip()
    try:
        hour_s, minute_s = raw.split(":", 1)
        hour = int(hour_s)
        minute = int(minute_s)
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return hour, minute
    except (TypeError, ValueError):
        pass
    hour_s, minute_s = fallback.split(":", 1)
    return int(hour_s), int(minute_s)


def _circular_mean_minutes(values: list[int]) -> int | None:
    if not values:
        return None
    import math

    x = 0.0
    y = 0.0
    for minute in values:
        ang = (minute / 1440) * math.pi * 2
        x += math.cos(ang)
        y += math.sin(ang)
    if x == 0 and y == 0:
        return values[0]
    mean = int(round((math.atan2(y, x) / (math.pi * 2)) * 1440)) % 1440
    if mean < 0:
        mean += 1440
    return mean


def _minutes_to_hhmm(minutes: int) -> str:
    hour = (minutes // 60) % 24
    minute = minutes % 60
    return f"{hour:02d}:{minute:02d}"


def _utc_to_local(dt: datetime, tz) -> datetime:
    naive = as_naive_utc(dt) or dt
    return naive.replace(tzinfo=timezone.utc).astimezone(tz)


def _local_to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        raise ValueError("local datetime must be timezone-aware")
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def sleep_window_for_night(
    night: date,
    *,
    start_hhmm: str,
    end_hhmm: str,
    tz,
) -> tuple[datetime, datetime]:
    start_h, start_m = _parse_hhmm(start_hhmm, "23:00")
    end_h, end_m = _parse_hhmm(end_hhmm, "07:00")
    end_local = datetime(night.year, night.month, night.day, end_h, end_m, tzinfo=tz)
    start_day = night if (start_h, start_m) < (end_h, end_m) else night - timedelta(days=1)
    start_local = datetime(start_day.year, start_day.month, start_day.day, start_h, start_m, tzinfo=tz)
    if end_local <= start_local:
        end_local = end_local + timedelta(days=1)
    return _local_to_utc(start_local), _local_to_utc(end_local)


def night_date_for_span(started_at: datetime, ended_at: datetime | None, tz) -> date:
    end = ended_at or (started_at + timedelta(hours=8))
    return _utc_to_local(end, tz).date()


def _lockup_covers_window(lockup: ChastityLockup, start: datetime, end: datetime) -> float:
    lock_start = as_naive_utc(lockup.started_at) or lockup.started_at
    lock_end = as_naive_utc(lockup.ended_at) or end
    overlap_start = max(lock_start, start)
    overlap_end = min(lock_end, end)
    if overlap_end <= overlap_start:
        return 0.0
    return (overlap_end - overlap_start).total_seconds()


def covering_lockup(
    lockups: list[ChastityLockup], membership_id: str, start: datetime, end: datetime
) -> ChastityLockup | None:
    best = None
    best_cover = 0.0
    for lockup in lockups:
        if lockup.for_membership_id != membership_id:
            continue
        cover = _lockup_covers_window(lockup, start, end)
        if cover > best_cover:
            best = lockup
            best_cover = cover
    if best is None or best_cover < MIN_LOCK_COVER_SECONDS:
        return None
    return best


def _break_overlaps(brk: ChastityBreak, start: datetime, end: datetime) -> bool:
    b_start = as_naive_utc(brk.started_at) or brk.started_at
    b_end = as_naive_utc(brk.ended_at) or end
    return b_end > start and b_start < end


def sleep_breaks_for_window(lockup: ChastityLockup, start: datetime, end: datetime) -> list[ChastityBreak]:
    found = []
    for brk in lockup.breaks or []:
        tags = tags_to_list(brk.tags or "")
        if not is_sleep_break(brk.break_type, brk.break_reason, tags):
            continue
        if _break_overlaps(brk, start, end):
            found.append(brk)
    return found


def is_auto_sleep_break(brk: ChastityBreak) -> bool:
    tags = tags_to_list(brk.tags or "")
    note = (brk.note or "").lower()
    return AUTO_SLEEP_TAG in tags or "auto-assigned sleep" in note


def average_sleep_times(
    lockups: list[ChastityLockup], membership_id: str, tz
) -> tuple[str, str, int]:
    starts: list[int] = []
    ends: list[int] = []
    for lockup in lockups:
        if lockup.for_membership_id != membership_id:
            continue
        for brk in lockup.breaks or []:
            tags = tags_to_list(brk.tags or "")
            if not brk.ended_at or not is_sleep_break(brk.break_type, brk.break_reason, tags):
                continue
            start_local = _utc_to_local(brk.started_at, tz)
            end_local = _utc_to_local(brk.ended_at, tz)
            starts.append(start_local.hour * 60 + start_local.minute)
            ends.append(end_local.hour * 60 + end_local.minute)
    start_mean = _circular_mean_minutes(starts)
    end_mean = _circular_mean_minutes(ends)
    if start_mean is None or end_mean is None:
        return "23:00", "07:00", 0
    return _minutes_to_hhmm(start_mean), _minutes_to_hhmm(end_mean), len(starts)


def configured_sleep_preset(dynamic: Dynamic | None) -> dict:
    presets = effective_unlock_presets(dynamic)
    for preset in presets:
        name = str(preset.get("name") or "").lower()
        btype = str(preset.get("break_type") or "").lower()
        if "sleep" in name or "sleep" in btype:
            return preset
    return {"name": "Sleep", "break_type": "authorized_sleep", "start": "23:00", "end": "07:00"}


def sleep_times_for_member(
    db: Session,
    dynamic: Dynamic | None,
    lockups: list[ChastityLockup],
    membership: Membership,
) -> tuple[str, str, int]:
    tz = membership_zone(db, membership)
    start, end, count = average_sleep_times(lockups, membership.id, tz)
    if count:
        return start, end, count
    preset = configured_sleep_preset(dynamic)
    return str(preset.get("start") or "23:00"), str(preset.get("end") or "07:00"), 0


def _load_lockups(db: Session, dynamic_id: str, membership_ids: list[str]) -> list[ChastityLockup]:
    if not membership_ids:
        return []
    return (
        db.query(ChastityLockup)
        .options(joinedload(ChastityLockup.breaks))
        .filter(
            ChastityLockup.dynamic_id == dynamic_id,
            ChastityLockup.for_membership_id.in_(membership_ids),
        )
        .all()
    )


def _night_logs(
    db: Session, dynamic_id: str, membership_id: str
) -> dict[str, ChastitySleepNight]:
    rows = (
        db.query(ChastitySleepNight)
        .filter(
            ChastitySleepNight.dynamic_id == dynamic_id,
            ChastitySleepNight.membership_id == membership_id,
        )
        .all()
    )
    return {row.night_date: row for row in rows}


def classify_night(
    *,
    night: date,
    lockups: list[ChastityLockup],
    membership_id: str,
    logs: dict[str, ChastitySleepNight],
    start_hhmm: str,
    end_hhmm: str,
    tz,
    now: datetime,
) -> dict | None:
    start, end = sleep_window_for_night(night, start_hhmm=start_hhmm, end_hhmm=end_hhmm, tz=tz)
    if end > now:
        return None
    lockup = covering_lockup(lockups, membership_id, start, end)
    log = logs.get(night.isoformat())
    breaks = sleep_breaks_for_window(lockup, start, end) if lockup else []
    if log and log.status in {"unlocked", "locked"}:
        status = log.status
        source = log.source or "manual"
    elif breaks:
        status = "unlocked"
        source = "auto" if all(is_auto_sleep_break(brk) for brk in breaks) else "manual"
    elif lockup:
        status = "locked"
        source = "implicit"
    else:
        return None
    return {
        "night_date": night.isoformat(),
        "status": status,
        "source": source,
        "lockup_id": lockup.id if lockup else (log.lockup_id if log else None),
        "break_ids": [brk.id for brk in breaks],
        "window_start": start,
        "window_end": end,
        "lockup": lockup,
    }


def recent_night_statuses(
    db: Session,
    dynamic_id: str,
    membership: Membership,
    *,
    now: datetime | None = None,
    window_days: int = WINDOW_DAYS,
) -> list[dict]:
    now = now or datetime.utcnow()
    dynamic = db.get(Dynamic, dynamic_id)
    lockups = _load_lockups(db, dynamic_id, [membership.id])
    tz = membership_zone(db, membership)
    start_hhmm, end_hhmm, _ = sleep_times_for_member(db, dynamic, lockups, membership)
    logs = _night_logs(db, dynamic_id, membership.id)
    today_local = _utc_to_local(now, tz).date()
    rows = []
    for offset in range(window_days, 0, -1):
        night = today_local - timedelta(days=offset - 1)
        classified = classify_night(
            night=night,
            lockups=lockups,
            membership_id=membership.id,
            logs=logs,
            start_hhmm=start_hhmm,
            end_hhmm=end_hhmm,
            tz=tz,
            now=now,
        )
        if classified:
            rows.append(classified)
    return rows


def sleep_default_for_member(
    db: Session,
    dynamic_id: str,
    membership: Membership,
    *,
    now: datetime | None = None,
) -> dict:
    nights = recent_night_statuses(db, dynamic_id, membership, now=now)
    statuses = [row["status"] for row in nights]
    default = majority_sleep_default(statuses)
    unlocked = sum(1 for status in statuses if status == "unlocked")
    locked = sum(1 for status in statuses if status == "locked")
    dynamic = db.get(Dynamic, dynamic_id)
    lockups = _load_lockups(db, dynamic_id, [membership.id])
    start_hhmm, end_hhmm, count = sleep_times_for_member(db, dynamic, lockups, membership)
    return {
        "membership_id": membership.id,
        "default": default,
        "manual_action": "locked" if default == "unlocked" else "unlocked",
        "window_days": WINDOW_DAYS,
        "nights_counted": len(statuses),
        "unlocked_nights": unlocked,
        "locked_nights": locked,
        "established": len(statuses) >= MIN_NIGHTS,
        "sleep_start": start_hhmm,
        "sleep_end": end_hhmm,
        "sleep_sample_count": count,
        "nights": [
            {
                "night_date": row["night_date"],
                "status": row["status"],
                "source": row["source"],
            }
            for row in nights
        ],
    }


def upsert_sleep_night(
    db: Session,
    *,
    dynamic_id: str,
    membership_id: str,
    night_date: str,
    status: str,
    source: str,
    lockup_id: str | None = None,
    break_id: str | None = None,
) -> ChastitySleepNight:
    row = (
        db.query(ChastitySleepNight)
        .filter(
            ChastitySleepNight.dynamic_id == dynamic_id,
            ChastitySleepNight.membership_id == membership_id,
            ChastitySleepNight.night_date == night_date,
        )
        .first()
    )
    if row is None:
        row = ChastitySleepNight(
            dynamic_id=dynamic_id,
            membership_id=membership_id,
            night_date=night_date,
        )
        db.add(row)
    row.status = status
    row.source = source
    row.lockup_id = lockup_id
    row.break_id = break_id
    row.updated_at = datetime.utcnow()
    return row


def record_sleep_break_night(
    db: Session,
    lockup: ChastityLockup,
    brk: ChastityBreak,
    *,
    source: str,
) -> None:
    membership = db.get(Membership, lockup.for_membership_id)
    if membership is None:
        return
    tz = membership_zone(db, membership)
    night = night_date_for_span(brk.started_at, brk.ended_at, tz).isoformat()
    upsert_sleep_night(
        db,
        dynamic_id=lockup.dynamic_id,
        membership_id=lockup.for_membership_id,
        night_date=night,
        status="unlocked",
        source=source,
        lockup_id=lockup.id,
        break_id=brk.id,
    )


def _ensure_aware_clip(lockup: ChastityLockup, start: datetime, end: datetime):
    clipped_start, clipped_end = clip_break_to_lockup(lockup, start, end)
    if clipped_end is None or clipped_end <= clipped_start:
        return None
    return clipped_start, clipped_end


def assign_auto_sleep_unlocks(
    db: Session,
    dynamic_id: str,
    membership: Membership,
    *,
    now: datetime | None = None,
) -> int:
    now = now or datetime.utcnow()
    summary = sleep_default_for_member(db, dynamic_id, membership, now=now)
    if summary["default"] != "unlocked":
        return 0
    dynamic = db.get(Dynamic, dynamic_id)
    lockups = _load_lockups(db, dynamic_id, [membership.id])
    tz = membership_zone(db, membership)
    start_hhmm, end_hhmm, _ = sleep_times_for_member(db, dynamic, lockups, membership)
    logs = _night_logs(db, dynamic_id, membership.id)
    today_local = _utc_to_local(now, tz).date()
    created = 0
    for offset in range(AUTO_ASSIGN_DAYS, 0, -1):
        night = today_local - timedelta(days=offset - 1)
        classified = classify_night(
            night=night,
            lockups=lockups,
            membership_id=membership.id,
            logs=logs,
            start_hhmm=start_hhmm,
            end_hhmm=end_hhmm,
            tz=tz,
            now=now,
        )
        if not classified or classified["status"] != "locked":
            continue
        if classified["source"] == "manual":
            continue
        lockup = classified["lockup"]
        if lockup is None:
            continue
        clipped = _ensure_aware_clip(lockup, classified["window_start"], classified["window_end"])
        if clipped is None:
            continue
        started_at, ended_at = clipped
        existing = sleep_breaks_for_window(lockup, started_at, ended_at)
        if existing:
            continue
        brk = ChastityBreak(
            lockup_id=lockup.id,
            break_type=ChastityBreakType.authorized_sleep,
            break_reason=SLEEP_REASON,
            started_at=started_at,
            ended_at=ended_at,
            note="Auto-assigned sleep unlock",
            tags=tags_to_string([SLEEP_REASON, AUTO_SLEEP_TAG]),
            created_by_membership_id=membership.id,
        )
        db.add(brk)
        db.flush()
        lockup.breaks.append(brk)
        upsert_sleep_night(
            db,
            dynamic_id=dynamic_id,
            membership_id=membership.id,
            night_date=night.isoformat(),
            status="unlocked",
            source="auto",
            lockup_id=lockup.id,
            break_id=brk.id,
        )
        logs[night.isoformat()] = (
            db.query(ChastitySleepNight)
            .filter(
                ChastitySleepNight.dynamic_id == dynamic_id,
                ChastitySleepNight.membership_id == membership.id,
                ChastitySleepNight.night_date == night.isoformat(),
            )
            .first()
        )
        created += 1
    return created


def sync_sleep_defaults(db: Session, dynamic_id: str, *, now: datetime | None = None) -> dict:
    memberships = db.query(Membership).filter(Membership.dynamic_id == dynamic_id).all()
    assigned = 0
    partners = []
    for sub in chastity_subs(memberships):
        assigned += assign_auto_sleep_unlocks(db, dynamic_id, sub, now=now)
        partners.append(sleep_default_for_member(db, dynamic_id, sub, now=now))
    if assigned:
        db.commit()
    return {"assigned": assigned, "partners": partners}


def log_sleep_night(
    db: Session,
    *,
    dynamic_id: str,
    membership: Membership,
    actor: Membership,
    night_date: str,
    status: str,
    now: datetime | None = None,
) -> dict:
    if status not in {"unlocked", "locked"}:
        raise ValueError("status must be unlocked or locked")
    now = now or datetime.utcnow()
    try:
        night = date.fromisoformat(night_date)
    except ValueError as exc:
        raise ValueError("Invalid night date") from exc

    dynamic = db.get(Dynamic, dynamic_id)
    lockups = _load_lockups(db, dynamic_id, [membership.id])
    tz = membership_zone(db, membership)
    start_hhmm, end_hhmm, _ = sleep_times_for_member(db, dynamic, lockups, membership)
    start, end = sleep_window_for_night(night, start_hhmm=start_hhmm, end_hhmm=end_hhmm, tz=tz)
    lockup = covering_lockup(lockups, membership.id, start, end)
    if lockup is None:
        raise ValueError("No lockup covers sleep on that night.")

    existing_breaks = []
    for row in lockups:
        existing_breaks.extend(sleep_breaks_for_window(row, start, end))

    if status == "locked":
        for brk in existing_breaks:
            db.delete(brk)
        db.flush()
        db.expire_all()
        upsert_sleep_night(
            db,
            dynamic_id=dynamic_id,
            membership_id=membership.id,
            night_date=night.isoformat(),
            status="locked",
            source="manual",
            lockup_id=lockup.id,
            break_id=None,
        )
    else:
        if existing_breaks:
            keep = existing_breaks[0]
            for extra in existing_breaks[1:]:
                db.delete(extra)
            upsert_sleep_night(
                db,
                dynamic_id=dynamic_id,
                membership_id=membership.id,
                night_date=night.isoformat(),
                status="unlocked",
                source="manual",
                lockup_id=lockup.id,
                break_id=keep.id,
            )
        else:
            clipped = _ensure_aware_clip(lockup, start, end)
            if clipped is None:
                raise ValueError("The usual sleep window is outside this lockup.")
            started_at, ended_at = clipped
            brk = ChastityBreak(
                lockup_id=lockup.id,
                break_type=ChastityBreakType.authorized_sleep,
                break_reason=SLEEP_REASON,
                started_at=started_at,
                ended_at=ended_at,
                note=SLEEP_REASON,
                tags=tags_to_string([SLEEP_REASON]),
                created_by_membership_id=actor.id,
            )
            db.add(brk)
            db.flush()
            upsert_sleep_night(
                db,
                dynamic_id=dynamic_id,
                membership_id=membership.id,
                night_date=night.isoformat(),
                status="unlocked",
                source="manual",
                lockup_id=lockup.id,
                break_id=brk.id,
            )
    db.flush()
    assign_auto_sleep_unlocks(db, dynamic_id, membership, now=now)
    db.commit()
    return sleep_default_for_member(db, dynamic_id, membership, now=now)


def night_status_map(
    db: Session,
    dynamic_id: str,
    membership: Membership,
    *,
    now: datetime | None = None,
    window_days: int = 400,
) -> dict[str, dict]:
    now = now or datetime.utcnow()
    rows = recent_night_statuses(
        db, dynamic_id, membership, now=now, window_days=window_days
    )
    return {row["night_date"]: row for row in rows}
