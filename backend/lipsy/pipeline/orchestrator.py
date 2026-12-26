"""Run the stages of one job in order, each as an isolated subprocess."""

from __future__ import annotations

import logging
import os
import signal
import subprocess
import sys
import time

from ..config import Settings
from ..logging_setup import log
from ..stages.base import STAGES, stage_dirname
from ..utils import read_json
from .store import JobStore, now

logger = logging.getLogger("lipsy.orchestrator")
OPTIONAL = {"quality"}
OFFLINE_ENV = {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
               "PYTORCH_ENABLE_MPS_FALLBACK": "1", "PYTHONUNBUFFERED": "1"}


def _kill(process: subprocess.Popen) -> None:
    try:
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=10)
    except ProcessLookupError:
        pass
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)


class Orchestrator:
    def __init__(self, store: JobStore, settings: Settings) -> None:
        self.store = store
        self.settings = settings
        self.stopping = False

    def run_job(self, job_id: str) -> str:
        directory = self.store.path(job_id)
        self.store.update(job_id, status="running", error="")
        log(logger, "job started", job=job_id)
        started = time.perf_counter()
        status, error = "completed", ""
        for stage in STAGES:
            if self.store.get(job_id)["stages"].get(stage, {}).get("status") == "done":
                continue
            if stage == "quality" and not self.settings.quality_check:
                self.store.update_stage(job_id, stage, status="skipped")
                continue
            outcome, message = self._run_stage(job_id, stage)
            if outcome == "cancelled" or (outcome == "failed" and stage not in OPTIONAL):
                status, error = outcome, message
                break
        self.store.update(job_id, status=status, error=error, finished_at=now(), stage=None)
        log(logger, "job finished", job=job_id, status=status, error=error,
            seconds=round(time.perf_counter() - started, 1),
            level=logging.INFO if status == "completed" else logging.ERROR)
        if status == "completed" and not self.settings.keep_work_files:
            for pattern in ("work/*/*.mp4", "work/*/*.wav"):
                for path in directory.glob(pattern):
                    path.unlink()
        return status

    def _run_stage(self, job_id: str, stage: str) -> tuple[str, str]:
        directory = self.store.path(job_id)
        cancel = directory / "cancel"
        if cancel.exists():
            return "cancelled", "Cancelled by user"
        self.store.update(job_id, stage=stage)
        self.store.update_stage(job_id, stage, status="running", started_at=now())
        log_path = directory / "logs" / f"{stage_dirname(stage)}.out.log"
        log_path.parent.mkdir(exist_ok=True)
        log(logger, "stage start", job=job_id, stage=stage)
        # Everything the stage or its libraries print is captured here.
        with open(log_path, "w", encoding="utf-8") as sink:
            process = subprocess.Popen(
                [sys.executable, "-m", "lipsy.stages.run", stage, str(directory)],
                stdout=sink, stderr=subprocess.STDOUT, env={**os.environ, **OFFLINE_ENV},
                start_new_session=True,
            )
            while process.poll() is None:
                if cancel.exists() or self.stopping:
                    _kill(process)
                    self.store.update_stage(job_id, stage, status="cancelled")
                    return "cancelled", (
                        "Server stopped" if self.stopping else "Cancelled by user")
                time.sleep(0.3)

        metrics_path = directory / "work" / stage_dirname(stage) / "metrics.json"
        metrics = read_json(metrics_path) if metrics_path.exists() else {}
        ok = process.returncode == 0
        error = "" if ok else metrics.get("error") or (
            f"Stage '{stage}' exited with code {process.returncode}; see {log_path.name}")
        self.store.update_stage(
            job_id, stage, status="done" if ok else "failed", seconds=metrics.get("seconds"),
            peak_rss_mb=metrics.get("peak_rss_mb"), error=error,
        )
        log(logger, "stage end", job=job_id, stage=stage, ok=ok, error=error, **{
            k: metrics.get(k) for k in ("seconds", "peak_rss_mb")})
        return ("ok" if ok else "failed"), error
