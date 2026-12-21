"""Use UBETRA's configured AI keys for media search, niche curation, and enrichment."""
from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy.orm import Session

from ...models import Dynamic, User
from ...services.llm import generate_text, is_llm_configured, resolve_llm_config_for_dynamic

log = logging.getLogger("ubetra.media")


def llm_forward_headers(user: User, dynamic: Dynamic | None) -> dict[str, str]:
    """Headers for the sidecar. Callers must never log the raw key."""
    config = resolve_llm_config_for_dynamic(user, dynamic)
    headers = {
        "X-Ubetra-Llm-Provider": config.provider or "",
        "X-Ubetra-Llm-Model": config.model or "",
        "X-Ubetra-Llm-Base-Url": config.base_url or "",
    }
    if config.api_key:
        headers["X-Ubetra-Llm-Key"] = config.api_key
    return headers


def public_llm_status(user: User, dynamic: Dynamic | None) -> dict[str, Any]:
    config = resolve_llm_config_for_dynamic(user, dynamic)
    return {
        "configured": is_llm_configured(user, dynamic),
        "provider": config.provider,
        "model": config.model,
        "using_server_default": config.using_server_default,
    }


def suggest_niches(
    *,
    user: User,
    dynamic: Dynamic,
    db: Session,
    query: str,
    known_tags: list[str],
) -> dict[str, Any]:
    if not is_llm_configured(user, dynamic):
        return {"ok": False, "niches": [], "queries": [], "detail": "No AI key configured in Settings."}
    catalog = ", ".join(known_tags[:80]) or "(none yet)"
    prompt = (
        "You help curate a private RedGIFs library.\n"
        f"User request: {query}\n"
        f"Known niches already in the library: {catalog}\n"
        "Reply with JSON only: "
        '{"niches":["..."],"queries":["creator or tag to collect"],"summary":"..."}\n'
        "Use adult RedGIFs niche names. No minors."
    )
    try:
        text = generate_text(
            user=user,
            user_prompt=prompt,
            dynamic_context="Media library niche search.",
            system_instruction="Return compact JSON only. Consensual adult media tags.",
            dynamic=dynamic,
            db=db,
        )
    except Exception as exc:
        log.info("media AI suggest failed: %s", type(exc).__name__)
        return {"ok": False, "niches": [], "queries": [], "detail": str(exc)}
    niches: list[str] = []
    queries: list[str] = []
    summary = ""
    try:
        start = text.find("{")
        end = text.rfind("}")
        parsed = json.loads(text[start : end + 1] if start >= 0 and end > start else text)
        if isinstance(parsed, dict):
            niches = [str(item).strip() for item in (parsed.get("niches") or []) if str(item).strip()]
            queries = [str(item).strip() for item in (parsed.get("queries") or []) if str(item).strip()]
            summary = str(parsed.get("summary") or "")
    except json.JSONDecodeError:
        summary = text[:400]
    return {"ok": True, "niches": niches, "queries": queries, "summary": summary}


def enrich_tags(
    *,
    user: User,
    dynamic: Dynamic,
    db: Session,
    creator: str,
    title: str,
    tags: list[str],
) -> dict[str, Any]:
    if not is_llm_configured(user, dynamic):
        return {"ok": False, "niches": tags, "summary": "", "detail": "No AI key configured in Settings."}
    prompt = (
        f"Creator: {creator}\nTitle: {title}\nExisting tags: {', '.join(tags)}\n"
        'Return JSON only: {"niches":["..."],"summary":"..."}'
    )
    try:
        text = generate_text(
            user=user,
            user_prompt=prompt,
            dynamic_context="Media library metadata enrichment.",
            system_instruction="Return compact JSON only. Consensual adult media tags.",
            dynamic=dynamic,
            db=db,
        )
    except Exception as exc:
        log.info("media AI enrich failed: %s", type(exc).__name__)
        return {"ok": False, "niches": tags, "summary": "", "detail": str(exc)}
    niches = list(tags)
    summary = ""
    try:
        start = text.find("{")
        end = text.rfind("}")
        parsed = json.loads(text[start : end + 1] if start >= 0 and end > start else text)
        if isinstance(parsed, dict):
            extra = [str(item).strip() for item in (parsed.get("niches") or []) if str(item).strip()]
            seen = {item.lower() for item in niches}
            for item in extra:
                if item.lower() not in seen:
                    niches.append(item)
                    seen.add(item.lower())
            summary = str(parsed.get("summary") or "")
    except json.JSONDecodeError:
        summary = text[:400]
    return {"ok": True, "niches": niches, "summary": summary}
