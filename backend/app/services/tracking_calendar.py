from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.orm import Session, joinedload

from ..models import (
    ChastityLockup,
    FeelingCheckIn,
    Membership,
    OrgTrackingEntry,
)
from ..timeutil import as_naive_utc, utc_iso
from .chastity import BREAK_TYPE_LABELS
from .tracking_events import is_orgasm_event, is_play_event


def resolve_timezone(name: str | None):
    raw = (name or "").strip()
    if not raw:
        return timezone.utc
    try:
        return ZoneInfo(raw)
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        return timezone.utc


def _local_date(dt: datetime, tz) -> date:
    naive = as_naive_utc(dt) or dt
    return naive.replace(tzinfo=timezone.utc).astimezone(tz).date()


def _utc_window(start_day: date, end_day: date, tz) -> tuple[datetime, datetime]:
    start_local = datetime.combine(start_day, datetime.min.time(), tzinfo=tz)
    end_local = datetime.combine(end_day, datetime.max.time().replace(microsecond=0), tzinfo=tz)
    start_utc = start_local.astimezone(timezone.utc).replace(tzinfo=None)
    end_utc = end_local.astimezone(timezone.utc).replace(tzinfo=None)
    return start_utc, end_utc


def _range_bounds(
    range_key: str,
    *,
    tz,
    anchor: date | None = None,
    year: int | None = None,
    month: int | None = None,
) -> tuple[datetime, datetime, list[date]]:
    today = anchor or datetime.now(tz).date()
    if range_key == "7d":
        start_day = today - timedelta(days=6)
        days = [start_day + timedelta(days=i) for i in range(7)]
    else:
        if year and month and 1 <= month <= 12:
            start_day = date(year, month, 1)
        else:
            start_day = today.replace(day=1)
        if start_day.month == 12:
            next_month = date(start_day.year + 1, 1, 1)
        else:
            next_month = date(start_day.year, start_day.month + 1, 1)
        end_day = next_month - timedelta(days=1)
        days = [start_day + timedelta(days=i) for i in range((end_day - start_day).days + 1)]
    start_dt, end_dt = _utc_window(days[0], days[-1], tz)
    return start_dt, end_dt, days


def _event_payload(
    *,
    event_id: str,
    kind: str,
    type_group: str,
    title: str,
    detail: str,
    at: datetime,
    membership_id: str,
    path: str,
) -> dict:
    return {
        "id": event_id,
        "kind": kind,
        "type_group": type_group,
        "title": title,
        "detail": detail,
        "at": utc_iso(at),
        "membership_id": membership_id,
        "path": path,
    }


def build_tracking_calendar(
    db: Session,
    dynamic_id: str,
    *,
    range_key: str = "month",
    membership_ids: list[str] | None = None,
    event_types: list[str] | None = None,
    timezone_name: str | None = None,
    year: int | None = None,
    month: int | None = None,
) -> dict:
    """Unified day grid for Tracking hub: chastity / orgasms / feelings."""
    range_key = "7d" if range_key == "7d" else "month"
    types = set(event_types or ["chastity", "orgasms", "feelings"])
    tz = resolve_timezone(timezone_name)
    start_dt, end_dt, days = _range_bounds(range_key, tz=tz, year=year, month=month)

    partners = (
        db.query(Membership)
        .filter(Membership.dynamic_id == dynamic_id)
        .order_by(Membership.display_name.asc())
        .all()
    )
    partner_filter = set(membership_ids) if membership_ids else None

    by_day: dict[str, list[dict]] = defaultdict(list)

    def add_event(at: datetime, payload: dict) -> None:
        by_day[_local_date(at, tz).isoformat()].append(payload)

    if "chastity" in types:
        lockups = (
            db.query(ChastityLockup)
            .options(joinedload(ChastityLockup.breaks))
            .filter(ChastityLockup.dynamic_id == dynamic_id)
            .all()
        )
        for lockup in lockups:
            if partner_filter and lockup.for_membership_id not in partner_filter:
                continue
            name = next((p.display_name for p in partners if p.id == lockup.for_membership_id), "Partner")
            if start_dt <= lockup.started_at <= end_dt:
                add_event(
                    lockup.started_at,
                    _event_payload(
                        event_id=f"lock-start-{lockup.id}",
                        kind="chastity_lockup",
                        type_group="chastity",
                        title=f"Lockup started · {name}",
                        detail=lockup.device_notes or "",
                        at=lockup.started_at,
                        membership_id=lockup.for_membership_id,
                        path=f"/dynamic/{dynamic_id}/chastity",
                    ),
                )
            if lockup.ended_at and start_dt <= lockup.ended_at <= end_dt:
                add_event(
                    lockup.ended_at,
                    _event_payload(
                        event_id=f"lock-end-{lockup.id}",
                        kind="chastity_release",
                        type_group="chastity",
                        title=f"Full release · {name}",
                        detail=lockup.release_notes or "",
                        at=lockup.ended_at,
                        membership_id=lockup.for_membership_id,
                        path=f"/dynamic/{dynamic_id}/chastity",
                    ),
                )
            for brk in lockup.breaks:
                if brk.ended_at is not None and brk.ended_at <= brk.started_at:
                    continue
                if start_dt <= brk.started_at <= end_dt:
                    label = BREAK_TYPE_LABELS.get(
                        brk.break_type.value if hasattr(brk.break_type, "value") else str(brk.break_type),
                        brk.break_reason,
                    )
                    add_event(
                        brk.started_at,
                        _event_payload(
                            event_id=f"break-start-{brk.id}",
                            kind="chastity_temp_unlock",
                            type_group="chastity",
                            title=f"Temp unlock · {label}",
                            detail=brk.note or brk.break_reason or "",
                            at=brk.started_at,
                            membership_id=lockup.for_membership_id,
                            path=f"/dynamic/{dynamic_id}/chastity",
                        ),
                    )
                if brk.ended_at and start_dt <= brk.ended_at <= end_dt:
                    add_event(
                        brk.ended_at,
                        _event_payload(
                            event_id=f"break-end-{brk.id}",
                            kind="chastity_relock",
                            type_group="chastity",
                            title=f"Locked again · {name}",
                            detail="",
                            at=brk.ended_at,
                            membership_id=lockup.for_membership_id,
                            path=f"/dynamic/{dynamic_id}/chastity",
                        ),
                    )

    if "orgasms" in types:
        entries = (
            db.query(OrgTrackingEntry)
            .filter(
                OrgTrackingEntry.dynamic_id == dynamic_id,
                OrgTrackingEntry.occurred_at >= start_dt,
                OrgTrackingEntry.occurred_at <= end_dt,
            )
            .order_by(OrgTrackingEntry.occurred_at.asc())
            .all()
        )
        for entry in entries:
            if partner_filter and entry.for_membership_id not in partner_filter:
                continue
            name = next((p.display_name for p in partners if p.id == entry.for_membership_id), "Partner")
            if is_orgasm_event(entry.event_type):
                kind = "orgasm"
                title = f"Orgasm · {name}"
            elif is_play_event(entry.event_type):
                kind = "play"
                title = f"Play · {name}"
            else:
                kind = "orgasm"
                title = f"Tracking · {name}"
            add_event(
                entry.occurred_at,
                _event_payload(
                    event_id=f"org-{entry.id}",
                    kind=kind,
                    type_group="orgasms",
                    title=title,
                    detail=(entry.notes or "")[:160],
                    at=entry.occurred_at,
                    membership_id=entry.for_membership_id,
                    path=f"/dynamic/{dynamic_id}/tracking",
                ),
            )

    if "feelings" in types:
        checkins = (
            db.query(FeelingCheckIn)
            .filter(
                FeelingCheckIn.dynamic_id == dynamic_id,
                FeelingCheckIn.occurred_at >= start_dt,
                FeelingCheckIn.occurred_at <= end_dt,
            )
            .order_by(FeelingCheckIn.occurred_at.asc())
            .all()
        )
        for checkin in checkins:
            if partner_filter and checkin.for_membership_id not in partner_filter:
                continue
            name = next((p.display_name for p in partners if p.id == checkin.for_membership_id), "Partner")
            add_event(
                checkin.occurred_at,
                _event_payload(
                    event_id=f"feel-{checkin.id}",
                    kind="feelings",
                    type_group="feelings",
                    title=f"Feelings · {name}",
                    detail=checkin.context or "",
                    at=checkin.occurred_at,
                    membership_id=checkin.for_membership_id,
                    path=f"/dynamic/{dynamic_id}/feelings",
                ),
            )

    day_rows = []
    max_dots = 4 if range_key == "month" else 8
    for day in days:
        key = day.isoformat()
        events = sorted(by_day.get(key, []), key=lambda e: e["at"] or "")
        day_rows.append(
            {
                "date": key,
                "weekday": day.strftime("%a"),
                "events": events,
                "overflow": max(0, len(events) - max_dots),
                "visible_events": events[:max_dots],
            }
        )

    tz_label = getattr(tz, "key", None) or "UTC"
    return {
        "range": range_key,
        "start": days[0].isoformat(),
        "end": days[-1].isoformat(),
        "timezone": tz_label,
        "max_dots_per_day": max_dots,
        "partners": [
            {"membership_id": p.id, "display_name": p.display_name, "role": p.role.value}
            for p in partners
        ],
        "days": day_rows,
    }
