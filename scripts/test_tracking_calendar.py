"""Tracking calendar: day buckets include event details for the clicked date."""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

BASE = os.environ.get("UBETRA_TEST_BASE", "http://127.0.0.1:8000")
API = BASE + "/api"


def req(method: str, path: str, data=None, token: str | None = None, expect: int | None = None, prefix: str = API):
    body = None if data is None else json.dumps(data).encode()
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(prefix + path, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as resp:
            raw = resp.read()
            if prefix == BASE:
                return {"status": resp.status, "bytes": len(raw), "text": raw.decode("utf-8", "replace")}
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


def day_row(calendar: dict, date_key: str) -> dict:
    for row in calendar.get("days") or []:
        if row.get("date") == date_key:
            return row
    raise AssertionError(f"missing day {date_key} in {calendar.get('start')}..{calendar.get('end')}")


def main() -> None:
    wait_healthy()
    stamp = str(int(time.time()))
    user = req(
        "POST",
        "/auth/register",
        {"username": f"cal{stamp}", "email": f"cal{stamp}@example.com", "password": "secret12"},
    )
    token = user.get("access_token")
    assert token, user

    req("PUT", "/auth/timezone", {"timezone": "America/Los_Angeles"}, token=token)

    dyn = req("POST", "/dynamics", {"name": "Calendar dynamic", "role": "dominant"}, token=token)
    dyn_id = dyn["id"]
    req(
        "POST",
        "/onboarding/features",
        {"enabled_optional": ["org_tracking", "chastity", "feelings"]},
        token=token,
    )
    partners = dyn.get("partners") or []
    membership_id = next((p["id"] for p in partners if p.get("is_you")), partners[0]["id"] if partners else None)
    if not membership_id:
        detail = req("GET", f"/dynamics/{dyn_id}", token=token)
        membership_id = detail["partners"][0]["id"]

    # 07:30 UTC on the 24th is still the evening of the 23rd in Los Angeles (UTC-8 in December).
    occurred = datetime(2026, 12, 24, 7, 30, tzinfo=timezone.utc)
    local_day = "2026-12-23"
    utc_day = "2026-12-24"

    entry = req(
        "POST",
        f"/dynamics/{dyn_id}/tracking",
        {
            "for_membership_id": membership_id,
            "event_type": "orgasm",
            "notes": "calendar day events",
            "orgasms": [{"tags": ["Full orgasm"]}],
            "occurred_at": occurred.isoformat().replace("+00:00", "Z"),
        },
        token=token,
    )
    assert entry.get("id"), entry

    feeling = req(
        "POST",
        f"/dynamics/{dyn_id}/feelings",
        {
            "for_membership_id": membership_id,
            "context": "ad_hoc",
            "horny_level": 4,
            "occurred_at": (occurred + timedelta(minutes=20)).isoformat().replace("+00:00", "Z"),
        },
        token=token,
    )
    assert feeling.get("id"), feeling

    calendar = req(
        "GET",
        f"/dynamics/{dyn_id}/tracking-calendar?range=month&year=2026&month=12&tz=America/Los_Angeles",
        token=token,
    )
    assert calendar.get("timezone") == "America/Los_Angeles", calendar
    local_row = day_row(calendar, local_day)
    kinds = {ev.get("kind") for ev in local_row.get("events") or []}
    assert "orgasm" in kinds, local_row
    assert "feelings" in kinds, local_row
    orgasm = next(ev for ev in local_row["events"] if ev["kind"] == "orgasm")
    assert orgasm.get("title"), orgasm
    assert orgasm.get("detail") == "calendar day events", orgasm
    assert str(orgasm.get("at") or "").endswith("Z"), orgasm
    assert orgasm.get("path"), orgasm
    assert local_row.get("visible_events"), local_row

    utc_calendar = req(
        "GET",
        f"/dynamics/{dyn_id}/tracking-calendar?range=month&year=2026&month=12&tz=UTC",
        token=token,
    )
    utc_row = day_row(utc_calendar, utc_day)
    utc_kinds = {ev.get("kind") for ev in utc_row.get("events") or []}
    assert "orgasm" in utc_kinds, utc_row
    print("timezone day buckets ok")

    js = req("GET", "/assets/app.js", prefix=BASE)
    text = js.get("text") or ""
    assert "Tap a day or event dot to see that day" in text, "calendar hint missing from app.js"
    assert "renderTrackingEventsCalendar(dynamicId, dynamic.partners" in text, "tracking hub calendar is not mounted"
    assert "renderTrackingDayEvents(dayEvents" in text, "chastity day sheet does not list events"
    print("frontend calendar wiring ok")
    print("tracking calendar tests passed")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(exc, file=sys.stderr)
        raise
