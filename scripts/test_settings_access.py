"""Settings access: unpaired setup, role switch, and keyholder toggle."""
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


def register(username: str, email: str) -> str:
    out = req("POST", "/auth/register", {"username": username, "email": email, "password": "secret12"})
    token = out.get("access_token")
    assert token, out
    return token


def main() -> None:
    wait_healthy()
    stamp = str(int(time.time()))
    sub_token = register(f"setsub{stamp}", f"setsub{stamp}@example.com")
    dyn = req(
        "POST",
        "/dynamics",
        {"name": "Setup dynamic", "role": "submissive"},
        token=sub_token,
    )
    dyn_id = dyn["id"]
    policy = req("GET", f"/dynamics/{dyn_id}/policy", token=sub_token)
    assert policy["you_are_dominant"] is False, policy
    assert policy["partner_joined"] is False, policy
    assert policy["can_manage_settings"] is True, policy
    assert policy["locked_setting_keys"] == [], policy
    print("unpaired sub policy ok")

    routing = req("GET", f"/settings/ai-routing?dynamic_id={dyn_id}", token=sub_token)
    assert routing.get("can_manage_settings") is True, routing
    saved = req(
        "PUT",
        f"/settings/ai-routing?dynamic_id={dyn_id}",
        {"routes": {"interview": ""}},
        token=sub_token,
    )
    assert saved.get("can_manage_settings") is True, saved
    print("unpaired sub AI routing ok")

    assistant = req(
        "PUT",
        f"/settings/assistant?dynamic_id={dyn_id}",
        {
            "tone": "balanced",
            "extra_instructions": "setup",
            "include_tracking": True,
        },
        token=sub_token,
    )
    assert assistant.get("can_manage_settings") is True, assistant
    assert assistant.get("extra_instructions") == "setup", assistant
    print("unpaired sub assistant settings ok")

    switched = req(
        "PATCH",
        f"/dynamics/{dyn_id}/role",
        {"role": "dominant"},
        token=sub_token,
    )
    you = next(p for p in switched["partners"] if p["is_you"])
    assert you["role"] == "dominant", switched
    req("PATCH", f"/dynamics/{dyn_id}/role", {"role": "submissive"}, token=sub_token)
    print("unpaired role switch ok")

    partner_token = register(f"setdom{stamp}", f"setdom{stamp}@example.com")
    joined = req(
        "POST",
        "/dynamics/join",
        {"invite_code": dyn["invite_code"], "role": "dominant"},
        token=partner_token,
    )
    assert len(joined.get("partners") or []) == 2, joined

    policy = req("GET", f"/dynamics/{dyn_id}/policy", token=sub_token)
    assert policy["partner_joined"] is True, policy
    assert policy["can_manage_settings"] is False, policy
    assert policy["locked_setting_keys"], policy
    print("paired sub restricted ok")

    req(
        "PUT",
        f"/settings/ai-routing?dynamic_id={dyn_id}",
        {"routes": {"interview": ""}},
        token=sub_token,
        expect=403,
    )
    req(
        "PATCH",
        f"/dynamics/{dyn_id}/role",
        {"role": "dominant"},
        token=sub_token,
        expect=409,
    )
    print("paired sub blocked ok")

    req(
        "PATCH",
        f"/dynamics/{dyn_id}/policy",
        {"sub_can_manage_settings": True},
        token=sub_token,
        expect=403,
    )
    granted = req(
        "PATCH",
        f"/dynamics/{dyn_id}/policy",
        {"sub_can_manage_settings": True},
        token=partner_token,
    )
    assert granted["sub_can_manage_settings"] is True, granted
    policy = req("GET", f"/dynamics/{dyn_id}/policy", token=sub_token)
    assert policy["can_manage_settings"] is True, policy
    req(
        "PUT",
        f"/settings/ai-routing?dynamic_id={dyn_id}",
        {"routes": {"interview": ""}},
        token=sub_token,
    )
    print("toggle grant ok")

    revoked = req(
        "PATCH",
        f"/dynamics/{dyn_id}/policy",
        {"sub_can_manage_settings": False},
        token=partner_token,
    )
    assert revoked["sub_can_manage_settings"] is False, revoked
    req(
        "PUT",
        f"/settings/ai-routing?dynamic_id={dyn_id}",
        {"routes": {"interview": ""}},
        token=sub_token,
        expect=403,
    )
    print("toggle revoke ok")
    print("settings access tests passed")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(exc, file=sys.stderr)
        raise
