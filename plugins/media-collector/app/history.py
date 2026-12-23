from __future__ import annotations

import json
import threading
import time
from typing import Any

from .config import get_settings

_lock = threading.Lock()


def _path():
    return get_settings().data_dir / "history.jsonl"


def append_history(event: dict[str, Any]) -> None:
    row = {"ts": time.time(), **event}
    path = _path()
    with _lock:
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, default=str) + "\n")


def read_history(limit: int = 100) -> list[dict[str, Any]]:
    path = _path()
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    with _lock:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    for line in lines[-limit:]:
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    rows.reverse()
    return rows
