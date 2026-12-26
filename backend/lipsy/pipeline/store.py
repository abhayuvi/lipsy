"""Filesystem job store: one directory per job, state in ``job.json``."""

from __future__ import annotations

import re
import shutil
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from ..stages.base import STAGES, stage_dirname
from ..utils import read_json, write_json

JOB_ID = re.compile(r"^[0-9]{8}-[0-9]{6}-[0-9a-f]{8}$")
TERMINAL = {"completed", "failed", "cancelled"}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fresh_stages() -> dict:
    return {name: {"status": "pending"} for name in STAGES}


class JobStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def path(self, job_id: str) -> Path:
        if not JOB_ID.match(job_id):
            raise KeyError(job_id)
        path = self.root / job_id
        if not (path / "job.json").exists():
            raise KeyError(job_id)
        return path

    def create(self, filename: str, suffix: str, options: dict) -> tuple[dict, Path]:
        """Return the new job and the path the upload must be written to."""
        job_id = f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:8]}"
        directory = self.root / job_id
        (directory / "input").mkdir(parents=True)
        job = {
            "id": job_id, "filename": filename, "status": "uploading", "stage": None,
            "error": "", "created_at": now(), "finished_at": None, "options": options,
            "stages": fresh_stages(),
        }
        write_json(directory / "job.json", job)
        return job, directory / "input" / f"original{suffix}"

    def get(self, job_id: str) -> dict:
        return read_json(self.path(job_id) / "job.json")

    def update(self, job_id: str, **changes) -> dict:
        with self._lock:
            job = self.get(job_id)
            job.update(changes)
            write_json(self.path(job_id) / "job.json", job)
            return job

    def update_stage(self, job_id: str, stage: str, **changes) -> dict:
        with self._lock:
            job = self.get(job_id)
            job["stages"].setdefault(stage, {}).update(changes)
            write_json(self.path(job_id) / "job.json", job)
            return job

    def list(self) -> list[dict]:
        jobs = []
        for path in sorted(self.root.glob("*/job.json"), reverse=True):
            jobs.append(read_json(path))
        return jobs

    def reset_from(self, job_id: str, stage: str) -> dict:
        """Discard results of ``stage`` and everything after it."""
        with self._lock:
            directory = self.path(job_id)
            job = self.get(job_id)
            for name in STAGES[STAGES.index(stage):]:
                shutil.rmtree(directory / "work" / stage_dirname(name), ignore_errors=True)
                job["stages"][name] = {"status": "pending"}
            shutil.rmtree(directory / "output", ignore_errors=True)
            (directory / "cancel").unlink(missing_ok=True)
            job.update(status="queued", error="", finished_at=None, stage=None)
            write_json(directory / "job.json", job)
            return job

    def delete(self, job_id: str) -> None:
        with self._lock:
            shutil.rmtree(self.path(job_id))
