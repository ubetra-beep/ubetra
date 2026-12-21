"""Proxy authenticated UBETRA requests to the internal RedGIFs collector sidecar."""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from typing import Any

from ...config import settings

log = logging.getLogger("ubetra.media")


class CollectorError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def collector_configured() -> bool:
    return bool((settings.collector_url or "").strip() and (settings.collector_token or "").strip())


def collector_status() -> dict[str, Any]:
    url = (settings.collector_url or "").strip().rstrip("/")
    if not url:
        return {"available": False, "detail": "Collector URL is not configured."}
    try:
        payload = _request("GET", "/api/health", auth=False, timeout=3)
        return {"available": payload.get("status") == "ok", "health": payload}
    except CollectorError as exc:
        return {"available": False, "detail": exc.detail}


def _request(
    method: str,
    path: str,
    *,
    body: dict | None = None,
    extra_headers: dict[str, str] | None = None,
    auth: bool = True,
    timeout: int = 30,
) -> dict[str, Any]:
    base = (settings.collector_url or "").strip().rstrip("/")
    if not base:
        raise CollectorError(503, "RedGIFs collector is not running. Start it with: docker compose --profile media up -d")
    token = (settings.collector_token or "").strip()
    if auth and not token:
        raise CollectorError(503, "Collector token is not configured.")
    data = None if body is None else json.dumps(body).encode()
    headers = {"Content-Type": "application/json"}
    if auth:
        headers["Authorization"] = f"Bearer {token}"
        headers["X-Collector-Token"] = token
    if extra_headers:
        headers.update(extra_headers)
    request = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            raw = resp.read()
            if not raw:
                return {"status": resp.status}
            return json.loads(raw)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        try:
            parsed = json.loads(detail)
            detail = parsed.get("detail") or detail
        except json.JSONDecodeError:
            pass
        log.info("collector %s %s failed: %s", method, path, exc.code)
        raise CollectorError(exc.code, str(detail)) from exc
    except urllib.error.URLError as exc:
        raise CollectorError(
            503,
            "RedGIFs collector is not reachable. Start it with: docker compose --profile media up -d",
        ) from exc


def collect(query: str, *, kind: str = "auto", tag: str = "", limit: int = 5) -> dict[str, Any]:
    return _request("POST", "/api/collect", body={"query": query, "kind": kind, "tag": tag, "limit": limit})


def list_jobs() -> dict[str, Any]:
    return _request("GET", "/api/jobs")


def get_job(job_id: str) -> dict[str, Any]:
    return _request("GET", f"/api/jobs/{job_id}")


def cancel_job(job_id: str) -> dict[str, Any]:
    return _request("POST", f"/api/jobs/{job_id}/cancel")


def history() -> dict[str, Any]:
    return _request("GET", "/api/history")


def enrich_via_sidecar(payload: dict[str, Any], llm_headers: dict[str, str]) -> dict[str, Any]:
    # Never log llm_headers — they contain the API key.
    return _request("POST", "/api/ai/enrich", body=payload, extra_headers=llm_headers, timeout=60)
