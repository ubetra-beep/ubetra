"""On-device Sensor defaults on, and the submissive can toggle it without approval."""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request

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


def main() -> None:
    wait_healthy()
    stamp = str(int(time.time()))
    dom = req(
        "POST",
        "/auth/register",
        {"username": f"sensordom{stamp}", "email": f"sensor-dom-{stamp}@example.com", "password": "secret12"},
    )
    sub = req(
        "POST",
        "/auth/register",
        {"username": f"sensorsub{stamp}", "email": f"sensor-sub-{stamp}@example.com", "password": "secret12"},
    )
    dyn = req("POST", "/dynamics", {"name": "Sensor dynamic", "role": "dominant"}, token=dom["access_token"])
    req(
        "POST",
        "/dynamics/join",
        {"invite_code": dyn["invite_code"], "role": "submissive"},
        token=sub["access_token"],
    )
    call = req("POST", f"/dynamics/{dyn['id']}/video/calls", {}, token=dom["access_token"])
    assert call["controls"]["sensor"] is True, call["controls"]
    print("new calls start with the on-device sensor on")

    accepted = req(
        "POST",
        f"/dynamics/{dyn['id']}/video/calls/{call['id']}/accept",
        {},
        token=sub["access_token"],
    )
    assert accepted["controls"]["sensor"] is True, accepted["controls"]

    turned_off = req(
        "PATCH",
        f"/dynamics/{dyn['id']}/video/calls/{call['id']}/controls",
        {"sensor": False},
        token=sub["access_token"],
    )
    assert turned_off["controls"]["sensor"] is False, turned_off["controls"]
    print("submissive can turn the sensor off")

    turned_on = req(
        "PATCH",
        f"/dynamics/{dyn['id']}/video/calls/{call['id']}/controls",
        {"sensor": True},
        token=sub["access_token"],
    )
    assert turned_on["controls"]["sensor"] is True, turned_on["controls"]
    print("submissive can turn the sensor on without keyholder approval")

    denied = req(
        "PATCH",
        f"/dynamics/{dyn['id']}/video/calls/{call['id']}/controls",
        {"red_light": True},
        token=sub["access_token"],
        expect=403,
    )
    assert denied.get("status") == 403 or "keyholder" in str(denied.get("detail", "")).lower(), denied
    print("submissive still cannot change other call controls")

    keyholder = req(
        "PATCH",
        f"/dynamics/{dyn['id']}/video/calls/{call['id']}/controls",
        {"sensor": False, "red_light": True},
        token=dom["access_token"],
    )
    assert keyholder["controls"]["sensor"] is False, keyholder["controls"]
    assert keyholder["controls"]["red_light"] is True, keyholder["controls"]
    print("keyholder can still change sensor and other controls")

    js = urllib.request.urlopen(BASE + "/assets/app.js", timeout=30).read().decode("utf-8", "replace")
    assert "Sensor on" in js and "paintVideoSensorButton" in js, "sub sensor toggle missing from app.js"
    print("frontend sensor toggle ok")
    print("video sensor tests passed")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(exc, file=sys.stderr)
        raise
