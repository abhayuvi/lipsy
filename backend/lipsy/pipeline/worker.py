"""Single background worker: one job at a time, so only one model is ever loaded."""

from __future__ import annotations

import logging
import queue
import threading

from .orchestrator import Orchestrator
from .store import now

logger = logging.getLogger("lipsy.worker")


class Worker:
    def __init__(self, orchestrator: Orchestrator) -> None:
        self.orchestrator = orchestrator
        self.store = orchestrator.store
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._thread = threading.Thread(target=self._loop, name="pipeline-worker", daemon=True)

    def start(self) -> None:
        """Recover jobs left behind by a previous run, then start consuming."""
        for job in reversed(self.store.list()):
            if job["status"] == "queued":
                self._queue.put(job["id"])
            elif job["status"] in {"running", "uploading"}:
                self.store.update(job["id"], status="failed", finished_at=now(), stage=None,
                                  error="Interrupted by a server restart. Press retry.")
        self._thread.start()

    def submit(self, job_id: str) -> None:
        self._queue.put(job_id)

    def stop(self) -> None:
        self.orchestrator.stopping = True
        self._queue.put(None)
        self._thread.join(timeout=20)

    def _loop(self) -> None:
        while (job_id := self._queue.get()) is not None:
            if self.orchestrator.stopping:
                break
            try:
                if self.store.get(job_id)["status"] == "queued":
                    self.orchestrator.run_job(job_id)
            except KeyError:
                logger.info("job %s was deleted before it ran", job_id)
            except Exception:
                logger.exception("job %s crashed the orchestrator", job_id)
                self.store.update(job_id, status="failed", error="Internal error; see server log",
                                  finished_at=now(), stage=None)
