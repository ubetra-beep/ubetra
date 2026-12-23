"""Internal RedGIFs collector. Auth is a shared token from UBETRA; never expose this port."""
from __future__ import annotations

import hmac
import json
import logging
import threading
import urllib.error
import urllib.request
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel, Field

from .collect import resolve_query, run_job
from .config import get_settings
from .history import read_history
from .jobs import JobStatus, store
from .paths import redgifs_root

log = logging.getLogger("media-collector")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

app = FastAPI(title="UBETRA RedGIFs Collector", version="1.0.0")


class CollectRequest(BaseModel):
    query: str = Field(..., min_length=1)
    kind: str = Field("auto", description="auto | creator | url | tag | niche")
    tag: str = ""
    limit: int = Field(5, ge=1, le=50)


class EnrichRequest(BaseModel):
    title: str = ""
    tags: list[str] = Field(default_factory=list)
    creator: str = ""


def require_token(
    authorization: str | None = Header(default=None),
    x_collector_token: str | None = Header(default=None, alias="X-Collector-Token"),
) -> None:
    expected = (get_settings().collector_token or "").strip()
    if not expected:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="collector token is not configured")
    provided = (x_collector_token or "").strip()
    if not provided and authorization:
        scheme, _, value = authorization.partition(" ")
        if scheme.lower() == "bearer":
            provided = value.strip()
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid collector token")


def _redact(value: str) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    if len(text) <= 4:
        return "••••"
    return f"••••{text[-4:]}"


@app.get("/api/health")
def health() -> dict[str, Any]:
    settings = get_settings()
    root = redgifs_root(settings.redgifs_dir)
    return {
        "status": "ok",
        "redgifs_dir": str(root),
        "token_configured": bool((settings.collector_token or "").strip()),
    }


@app.get("/api/meta", dependencies=[Depends(require_token)])
def meta() -> dict[str, Any]:
    settings = get_settings()
    return {
        "handled": ["redgifs"],
        "redgifs_dir": settings.redgifs_dir,
        "layout": "vault/redgifs/<creator>/",
        "ai": "Keys are supplied per request by UBETRA. This sidecar stores no AI keys.",
    }


@app.post("/api/collect", dependencies=[Depends(require_token)])
def collect(body: CollectRequest) -> dict[str, Any]:
    try:
        url, kind, tag = resolve_query(body.query, body.kind, body.tag)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    job = store.create(body.query.strip(), kind=kind, tag=tag, limit=body.limit)
    thread = threading.Thread(target=run_job, args=(job,), daemon=True)
    thread.start()
    return job.to_dict()


@app.get("/api/jobs", dependencies=[Depends(require_token)])
def list_jobs() -> dict[str, Any]:
    return {"jobs": [job.to_dict() for job in store.list()]}


@app.get("/api/jobs/{job_id}", dependencies=[Depends(require_token)])
def get_job(job_id: str) -> dict[str, Any]:
    job = store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return job.to_dict()


@app.post("/api/jobs/{job_id}/cancel", dependencies=[Depends(require_token)])
def cancel_job(job_id: str) -> dict[str, Any]:
    job = store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    job.cancel_requested = True
    if job.status in {JobStatus.queued, JobStatus.running}:
        job.log("Cancel requested")
    return job.to_dict()


@app.get("/api/history", dependencies=[Depends(require_token)])
def history() -> dict[str, Any]:
    return {"history": read_history()}


def _openai_compatible_chat(*, api_key: str, base_url: str, model: str, prompt: str) -> str:
    root = (base_url or "https://api.openai.com/v1").rstrip("/")
    payload = json.dumps(
        {
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": "Return compact JSON only: {\"niches\": [..], \"summary\": \"..\"}. Adult RedGIFs tags only.",
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
        }
    ).encode()
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(f"{root}/chat/completions", data=payload, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=45) as resp:
        data = json.loads(resp.read().decode())
    choices = data.get("choices") or []
    if not choices:
        return ""
    message = choices[0].get("message") or {}
    return str(message.get("content") or "")


@app.post("/api/ai/enrich", dependencies=[Depends(require_token)])
def enrich(
    body: EnrichRequest,
    x_ubetra_llm_key: str | None = Header(default=None, alias="X-Ubetra-Llm-Key"),
    x_ubetra_llm_provider: str | None = Header(default=None, alias="X-Ubetra-Llm-Provider"),
    x_ubetra_llm_model: str | None = Header(default=None, alias="X-Ubetra-Llm-Model"),
    x_ubetra_llm_base_url: str | None = Header(default=None, alias="X-Ubetra-Llm-Base-Url"),
) -> dict[str, Any]:
    """Optional metadata enrichment. Keys arrive per request and are never stored or logged."""
    api_key = (x_ubetra_llm_key or "").strip()
    provider = (x_ubetra_llm_provider or "").strip() or "openai"
    model = (x_ubetra_llm_model or "").strip() or "gpt-4o-mini"
    base_url = (x_ubetra_llm_base_url or "").strip()
    log.info(
        "enrich request provider=%s model=%s key=%s creator=%s",
        provider,
        model,
        _redact(api_key),
        body.creator,
    )
    if not api_key and provider not in {"lmstudio", "openai_compatible"}:
        raise HTTPException(status_code=400, detail="UBETRA did not forward an AI key")
    prompt = (
        f"Creator: {body.creator}\nTitle: {body.title}\nTags: {', '.join(body.tags)}\n"
        "Suggest RedGIFs niches that fit these tags."
    )
    try:
        if provider in {"openai", "openrouter", "lmstudio", "openai_compatible", "server"}:
            if provider == "openrouter" and not base_url:
                base_url = "https://openrouter.ai/api/v1"
            text = _openai_compatible_chat(api_key=api_key if api_key != "local" else "", base_url=base_url, model=model, prompt=prompt)
        else:
            # Gemini and others: UBETRA backend normally handles these. Sidecar only
            # accepts OpenAI-compatible forwarding; otherwise return tags unchanged.
            text = json.dumps({"niches": body.tags, "summary": "passthrough"})
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError) as exc:
        raise HTTPException(status_code=502, detail=f"AI enrich failed: {exc}") from exc
    niches = list(body.tags)
    summary = ""
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            raw = parsed.get("niches") or []
            if isinstance(raw, list):
                niches = [str(item).strip() for item in raw if str(item).strip()]
            summary = str(parsed.get("summary") or "")
    except json.JSONDecodeError:
        summary = text[:400]
    return {"ok": True, "niches": niches, "summary": summary, "provider": provider, "model": model}
