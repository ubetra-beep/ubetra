"""Smart censor defaults to on-device and either partner can change it."""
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
        {"username": f"censordom{stamp}", "email": f"censor-dom-{stamp}@example.com", "password": "secret12"},
    )
    sub = req(
        "POST",
        "/auth/register",
        {"username": f"censorsub{stamp}", "email": f"censor-sub-{stamp}@example.com", "password": "secret12"},
    )
    dyn = req("POST", "/dynamics", {"name": "Censor dynamic", "role": "dominant"}, token=dom["access_token"])
    policy = req("GET", f"/dynamics/{dyn['id']}/policy", token=dom["access_token"])
    assert policy["ml_censor_mode"] == "client", policy
    print("new dynamics default smart censor to client")

    req(
        "POST",
        "/dynamics/join",
        {"invite_code": dyn["invite_code"], "role": "submissive"},
        token=sub["access_token"],
    )
    sub_policy = req("GET", f"/dynamics/{dyn['id']}/policy", token=sub["access_token"])
    assert sub_policy["can_manage_settings"] is False, sub_policy
    assert "video.ml_censor_mode" not in (sub_policy.get("locked_setting_keys") or []), sub_policy
    print("smart censor is not a locked keyholder setting")

    updated = req(
        "PATCH",
        f"/dynamics/{dyn['id']}/policy",
        {"ml_censor_mode": "off"},
        token=sub["access_token"],
    )
    assert updated["ml_censor_mode"] == "off", updated
    restored = req(
        "PATCH",
        f"/dynamics/{dyn['id']}/policy",
        {"ml_censor_mode": "client"},
        token=sub["access_token"],
    )
    assert restored["ml_censor_mode"] == "client", restored
    print("submissive can change smart censor without approval")

    req(
        "PATCH",
        f"/dynamics/{dyn['id']}/policy",
        {"task_push_enabled": False},
        token=sub["access_token"],
        expect=403,
    )
    print("submissive still cannot change keyholder task settings")

    call = req("POST", f"/dynamics/{dyn['id']}/video/calls", {}, token=dom["access_token"])
    assert call["controls"]["sensor"] is False, call["controls"]
    print("video Sensor stays off by default")

    js = urllib.request.urlopen(BASE + "/assets/app.js", timeout=30).read().decode("utf-8", "replace")
    assert "/assets/vendor/nsfw-model/" in js, "vendored censor model path missing"
    assert "cdn.jsdelivr.net/npm/nsfwjs" not in js, "censor still loads nsfwjs from the CDN"
    model = urllib.request.urlopen(BASE + "/assets/vendor/nsfw-model/model.json", timeout=30)
    assert model.status == 200
    print("vendored censor model is served")
    print("smart censor tests passed")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(exc, file=sys.stderr)
        raise
