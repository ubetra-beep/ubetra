from __future__ import annotations

import re

# Hard content rules for this private adult pipeline.
# Smoke tests and scenery jobs should stay free of people entirely.
_MINOR_PATTERNS = [
    r"\bchild(?:ren)?\b",
    r"\bkid(?:s|do)?\b",
    r"\bminor(?:s)?\b",
    r"\bunderage\b",
    r"\bteen(?:s|ager|agers)?\b",
    r"\bpreteen\b",
    r"\btoddler\b",
    r"\binfant\b",
    r"\bbaby\b",
    r"\bloli\b",
    r"\bshota\b",
    r"\bschoolgirl\b",
    r"\bschoolboy\b",
    r"\byoung girl\b",
    r"\byoung boy\b",
    r"\b1[0-7]\s*(?:year|yr)s?\s*old\b",
]

_REAL_PERSON_HINTS = [
    r"\bdeepfake\b",
    r"\breal person\b",
    r"\bcelebrity\b",
    r"\blookalike of\b",
]


class SafetyError(ValueError):
    pass


def _hits(text: str, patterns: list[str]) -> list[str]:
    found: list[str] = []
    lowered = text.lower()
    for pattern in patterns:
        if re.search(pattern, lowered, flags=re.IGNORECASE):
            found.append(pattern)
    return found


def check_prompt_text(*parts: str) -> None:
    blob = "\n".join(p for p in parts if p)
    if not blob.strip():
        return
    minor_hits = _hits(blob, _MINOR_PATTERNS)
    if minor_hits:
        raise SafetyError(
            "Job text matches a blocked minor-related pattern. "
            "This pipeline is adult-only and fictional-adults-only."
        )
    real_hits = _hits(blob, _REAL_PERSON_HINTS)
    if real_hits:
        raise SafetyError(
            "Job text looks like a real-person or deepfake request. "
            "Use fictional adult characters only."
        )
