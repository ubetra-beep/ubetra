"""Adaptive sleep-unlock defaults, manual locked nights, and calendar events."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

MIN_NIGHTS = 10


def majority_sleep_default(statuses: list[str]) -> str:
    classified = [status for status in statuses if status in {"unlocked", "locked"}]
    if len(classified) < MIN_NIGHTS:
        return "locked"
    unlocked = sum(1 for status in classified if status == "unlocked")
    locked = len(classified) - unlocked
    if unlocked > locked:
        return "unlocked"
    return "locked"


def sleep_window_for_night(night, *, start_hhmm: str, end_hhmm: str, tz):
    start_h, start_m = [int(part) for part in start_hhmm.split(":", 1)]
    end_h, end_m = [int(part) for part in end_hhmm.split(":", 1)]
    end_local = datetime(night.year, night.month, night.day, end_h, end_m, tzinfo=tz)
    start_day = night if (start_h, start_m) < (end_h, end_m) else night - timedelta(days=1)
    start_local = datetime(start_day.year, start_day.month, start_day.day, start_h, start_m, tzinfo=tz)
    if end_local <= start_local:
        end_local = end_local + timedelta(days=1)
    return (
        start_local.astimezone(timezone.utc).replace(tzinfo=None),
        end_local.astimezone(timezone.utc).replace(tzinfo=None),
    )

BASE = os.environ.get("UBETRA_TEST_BASE", "http://127.0.0.1:8000")
API = BASE + "/api"


def req(method: str, path: str, data=None, token: str | None = None, expect: int | None = None):
    body = None if data is None else json.dumps(data).encode()
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(API + path, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as resp:
            raw = resp.read()
            payload = json.loads(raw) if raw else {"status": resp.status}
            if expect is not None and resp.status != expect:
                raise AssertionError(f"{method} {path} expected {expect}, got {resp.status}: {payload}")
            return payload
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode()
        if expect is not None and exc.code == expect:
            try:
                return json.loads(detail)
            except json.JSONDecodeError:
                return {"detail": detail, "status": exc.code}
        raise AssertionError(f"{method} {path} failed {exc.code}: {detail}") from exc


def wait_healthy(tries: int = 60) -> None:
    last = None
    for _ in range(tries):
        try:
            payload = req("GET", "/health")
            if payload.get("status") == "ok":
                return
            last = payload
        except Exception as exc:
            last = exc
        time.sleep(1)
    raise SystemExit(f"server did not become healthy: {last}")


def register(username: str, email: str) -> str:
    out = req("POST", "/auth/register", {"username": username, "email": email, "password": "secret12"})
    token = out.get("access_token")
    assert token, out
    req("PUT", "/auth/timezone", {"timezone": "UTC"}, token=token)
    return token


def iso(dt: datetime) -> str:
    return dt.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")


def sleep_breaks(lockups: list[dict]) -> list[dict]:
    found = []
    for lockup in lockups:
        for brk in lockup.get("breaks") or []:
            blob = " ".join(
                [
                    str(brk.get("break_type") or ""),
                    str(brk.get("break_reason") or ""),
                    " ".join(brk.get("tags") or []),
                    str(brk.get("note") or ""),
                ]
            ).lower()
            if "sleep" in blob:
                found.append(brk)
    return found


def test_majority_rules() -> None:
    assert majority_sleep_default([]) == "locked"
    assert majority_sleep_default(["unlocked"] * (MIN_NIGHTS - 1)) == "locked"
    assert majority_sleep_default(["unlocked"] * MIN_NIGHTS) == "unlocked"
    assert majority_sleep_default(["locked"] * MIN_NIGHTS) == "locked"
    tied = ["unlocked"] * 8 + ["locked"] * 8
    assert majority_sleep_default(tied) == "locked"
    flipped = ["unlocked"] * 8 + ["locked"] * 9
    assert majority_sleep_default(flipped) == "locked"
    print("majority rules ok")


def test_sleep_window() -> None:
    night = datetime(2026, 12, 20, tzinfo=timezone.utc).date()
    start, end = sleep_window_for_night(night, start_hhmm="23:00", end_hhmm="07:00", tz=timezone.utc)
    assert start == datetime(2026, 12, 19, 23, 0)
    assert end == datetime(2026, 12, 20, 7, 0)
    print("sleep window ok")


def setup_pair(stamp: str):
    dom = register(f"sleepdom{stamp}", f"sleepdom{stamp}@example.com")
    dyn = req("POST", "/dynamics", {"name": "Sleep dynamic", "role": "dominant"}, token=dom)
    req(
        "POST",
        "/onboarding/features",
        {"enabled_optional": ["org_tracking", "chastity", "history"]},
        token=dom,
    )
    sub = register(f"sleepsub{stamp}", f"sleepsub{stamp}@example.com")
    joined = req(
        "POST",
        "/dynamics/join",
        {"invite_code": dyn["invite_code"], "role": "submissive"},
        token=sub,
    )
    partners = joined.get("partners") or req("GET", f"/dynamics/{dyn['id']}", token=dom).get("partners") or []
    sub_member = next(p for p in partners if p.get("role") == "submissive")
    req(
        "PUT",
        f"/dynamics/{dyn['id']}/chastity/settings",
        {
            "membership_id": sub_member["id"],
            "chastity_enabled": True,
            "chastity_max_lock_hours": None,
        },
        token=dom,
    )
    return dyn["id"], dom, sub, sub_member["id"]


def add_unlock(dyn_id: str, token: str, lockup_id: str, night: datetime) -> None:
    start = night - timedelta(hours=1)
    start = start.replace(hour=23, minute=0, second=0, microsecond=0)
    end = night.replace(hour=7, minute=0, second=0, microsecond=0)
    req(
        "POST",
        f"/dynamics/{dyn_id}/chastity/{lockup_id}/breaks/historical",
        {
            "break_type": "authorized_sleep",
            "break_reason": "Sleep",
            "started_at": iso(start),
            "ended_at": iso(end),
            "note": "Sleep",
            "tags": ["Sleep"],
        },
        token=token,
    )


def partner_default(payload: dict, membership_id: str) -> dict:
    return next(row for row in payload["partners"] if row["membership_id"] == membership_id)


def test_http_flow() -> None:
    wait_healthy()
    stamp = str(int(time.time()))
    dyn_id, dom, sub, sub_id = setup_pair(stamp)

    empty = req("GET", f"/dynamics/{dyn_id}/chastity/sleep-defaults", token=sub)
    empty_partner = partner_default(empty, sub_id)
    assert empty_partner["default"] == "locked", empty_partner
    assert empty_partner["established"] is False, empty_partner
    print("empty history keeps locked default")

    now = datetime.now(timezone.utc).replace(tzinfo=None, minute=0, second=0, microsecond=0)
    lock_start = (now - timedelta(days=28)).replace(hour=12)
    lockup = req(
        "POST",
        f"/dynamics/{dyn_id}/chastity/historical",
        {
            "for_membership_id": sub_id,
            "started_at": iso(lock_start),
            "ended_at": iso(now.replace(hour=11) if now.hour >= 11 else now),
            "note": "sleep default fixture",
            "ended_kind": "historical",
        },
        token=dom,
    )
    lockup_id = lockup["id"]

    today = now.date()
    last_complete = today if now.hour >= 7 else today - timedelta(days=1)
    # Leave the two most recent nights unlogged so auto-assign has work to do.
    unlock_nights = [last_complete - timedelta(days=offset) for offset in range(2, 18)]
    for night in unlock_nights:
        add_unlock(dyn_id, sub, lockup_id, datetime(night.year, night.month, night.day))

    defaults = req("GET", f"/dynamics/{dyn_id}/chastity/sleep-defaults", token=sub)
    partner = partner_default(defaults, sub_id)
    assert partner["established"] is True, partner
    assert partner["default"] == "unlocked", partner
    assert partner["manual_action"] == "locked", partner
    print("weeks of sleep unlocks establish unlocked default")

    lockups = req("GET", f"/dynamics/{dyn_id}/chastity", token=sub)
    first_count = len(sleep_breaks(lockups))
    auto_notes = [brk for brk in sleep_breaks(lockups) if "auto-assigned" in str(brk.get("note") or "").lower()]
    assert auto_notes, sleep_breaks(lockups)
    print("auto-assigned sleep unlocks", len(auto_notes))

    again = req("GET", f"/dynamics/{dyn_id}/chastity", token=sub)
    assert len(sleep_breaks(again)) == first_count
    print("no duplicate auto unlocks")

    locked_night = last_complete.isoformat()
    logged = req(
        "POST",
        f"/dynamics/{dyn_id}/chastity/sleep-nights",
        {"for_membership_id": sub_id, "night_date": locked_night, "status": "locked"},
        token=sub,
    )
    night_row = next(row for row in partner_default(logged, sub_id)["nights"] if row["night_date"] == locked_night)
    assert night_row["status"] == "locked", night_row
    assert night_row["source"] == "manual", night_row
    after_lock = req("GET", f"/dynamics/{dyn_id}/chastity", token=sub)
    remaining = [
        brk
        for brk in sleep_breaks(after_lock)
        if str(brk.get("ended_at") or "").startswith(locked_night)
    ]
    assert remaining == [], remaining
    print("manual locked sleep overrides default unlock")

    req(
        "POST",
        f"/dynamics/{dyn_id}/chastity/sleep-nights",
        {"for_membership_id": sub_id, "night_date": locked_night, "status": "unlocked"},
        token=sub,
    )
    restored = req("GET", f"/dynamics/{dyn_id}/chastity", token=sub)
    restored_night = [
        brk
        for brk in sleep_breaks(restored)
        if str(brk.get("ended_at") or "").startswith(locked_night)
    ]
    assert len(restored_night) == 1, restored_night
    print("night can be switched back to a sleep unlock")

    locked_targets = [last_complete - timedelta(days=offset) for offset in range(12)]
    for night in locked_targets:
        req(
            "POST",
            f"/dynamics/{dyn_id}/chastity/sleep-nights",
            {"for_membership_id": sub_id, "night_date": night.isoformat(), "status": "locked"},
            token=sub,
        )
    flipped = partner_default(
        req("GET", f"/dynamics/{dyn_id}/chastity/sleep-defaults", token=dom),
        sub_id,
    )
    assert flipped["default"] == "locked", flipped
    assert flipped["manual_action"] == "unlocked", flipped
    print("locked sleep majority flips the default")

    before_extra = len(sleep_breaks(req("GET", f"/dynamics/{dyn_id}/chastity", token=sub)))
    req("GET", f"/dynamics/{dyn_id}/chastity/sleep-defaults", token=sub)
    after_extra = len(sleep_breaks(req("GET", f"/dynamics/{dyn_id}/chastity", token=sub)))
    assert after_extra == before_extra
    print("locked default does not auto-assign unlocks")

    year = last_complete.year
    report = req("GET", f"/dynamics/{dyn_id}/history/reports/chastity-days?year={year}", token=dom)
    day = next(
        item
        for partner_row in report["partners"]
        for item in partner_row["days"]
        if item["date"] == locked_night
    )
    assert day.get("sleep_night") == "locked", day
    print("calendar report reflects locked night")

    occurred = datetime.now(timezone.utc).replace(tzinfo=None, second=0, microsecond=0) - timedelta(minutes=5)
    if occurred.date() != last_complete:
        occurred = datetime(last_complete.year, last_complete.month, last_complete.day, 12, 0)
    req(
        "POST",
        f"/dynamics/{dyn_id}/tracking",
        {
            "for_membership_id": sub_id,
            "event_type": "orgasm",
            "occurred_at": iso(occurred),
            "notes": "calendar dot fixture",
            "tags": ["denied"],
            "orgasms": [{"tags": ["denied"]}],
        },
        token=sub,
    )
    report = req("GET", f"/dynamics/{dyn_id}/history/reports/chastity-days?year={year}", token=dom)
    day = next(
        item
        for partner_row in report["partners"]
        for item in partner_row["days"]
        if item["date"] == locked_night
    )
    assert day.get("sex_dots"), day
    assert day.get("events"), day
    print("calendar day includes events for dots")


def main() -> None:
    test_majority_rules()
    test_sleep_window()
    if os.environ.get("UBETRA_SKIP_HTTP") == "1":
        print("skip http")
        return
    test_http_flow()
    print("sleep defaults passed")


if __name__ == "__main__":
    main()
