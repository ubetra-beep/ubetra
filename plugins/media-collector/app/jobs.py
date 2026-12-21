from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from .history import append_history


class JobStatus(str, Enum):
    queued = "queued"
    running = "running"
    done = "done"
    failed = "failed"
    cancelled = "cancelled"


@dataclass
class Job:
    id: str
    query: str
    kind: str = "auto"
    tag: str = ""
    limit: int = 5
    status: JobStatus = JobStatus.queued
    messages: list[str] = field(default_factory=list)
    result: dict[str, Any] = field(default_factory=dict)
    cancel_requested: bool = False
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    def log(self, msg: str) -> None:
        self.messages.append(msg)
        self.updated_at = time.time()

    def set_status(self, status: JobStatus) -> None:
        prev = self.status
        self.status = status
        self.updated_at = time.time()
        if prev != status:
            append_history(
                {
                    "event": "status_change",
                    "job_id": self.id,
                    "query": self.query,
                    "kind": self.kind,
                    "tag": self.tag,
                    "from": prev.value,
                    "to": status.value,
                    "downloaded": (self.result or {}).get("downloaded_batch"),
                }
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "query": self.query,
            "kind": self.kind,
            "tag": self.tag,
            "limit": self.limit,
            "status": self.status.value,
            "messages": list(self.messages),
            "result": dict(self.result),
            "cancel_requested": self.cancel_requested,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class JobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def create(self, query: str, *, kind: str, tag: str, limit: int) -> Job:
        job = Job(id=uuid.uuid4().hex[:12], query=query, kind=kind, tag=tag, limit=limit)
        with self._lock:
            self._jobs[job.id] = job
        append_history({"event": "queued", "job_id": job.id, "query": query, "kind": kind, "tag": tag})
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def list(self, limit: int = 50) -> list[Job]:
        with self._lock:
            rows = sorted(self._jobs.values(), key=lambda item: item.created_at, reverse=True)
        return rows[:limit]


store = JobStore()
