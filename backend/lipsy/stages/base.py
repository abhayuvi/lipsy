"""Contract shared by all pipeline stages."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..config import Settings
from ..logging_setup import log
from ..utils import read_json, write_json

# Execution order. The index is used to prefix work directories and logs.
STAGES = (
    "ingest", "asr", "translate", "tts", "voice", "timing", "faces", "lipsync", "mux", "quality",
)


def stage_dirname(stage: str) -> str:
    return f"{STAGES.index(stage) + 1:02d}_{stage}"


@dataclass
class StageContext:
    """Everything a stage may touch. Stages communicate only through files."""

    name: str
    job_dir: Path
    settings: Settings
    options: dict = field(default_factory=dict)

    @property
    def logger(self) -> logging.Logger:
        return logging.getLogger(f"lipsy.stage.{self.name}")

    @property
    def out_dir(self) -> Path:
        path = self.work_dir(self.name)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def work_dir(self, stage: str) -> Path:
        return self.job_dir / "work" / stage_dirname(stage)

    def read(self, stage: str, filename: str) -> Any:
        return read_json(self.work_dir(stage) / filename)

    def write(self, filename: str, payload: Any) -> None:
        write_json(self.out_dir / filename, payload)
        log(self.logger, "artifact written", file=filename)

    def log(self, msg: str, /, level: int = logging.INFO, **data: Any) -> None:
        log(self.logger, msg, level=level, **data)

    def progress(self, fraction: float, detail: str = "") -> None:
        write_json(
            self.job_dir / "progress.json",
            {"stage": self.name, "fraction": round(fraction, 3), "detail": detail},
        )
