"""Run one stage in its own process: ``python -m lipsy.stages.run <stage> <job_dir>``.

Process isolation guarantees each model is fully unloaded before the next one loads.
"""

from __future__ import annotations

import argparse
import importlib
import logging
import os
import platform
import resource
import sys
import time
from pathlib import Path

from ..config import load_settings
from ..errors import UserError
from ..logging_setup import setup_logging
from ..utils import read_json, write_json
from .base import STAGES, StageContext, stage_dirname

EXIT_USER_ERROR = 2


def peak_rss_mb() -> float:
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(usage / (1024 * 1024 if sys.platform == "darwin" else 1024), 1)


def run_stage(stage: str, job_dir: Path) -> int:
    setup_logging(job_dir / "logs", stage_dirname(stage))
    job = read_json(job_dir / "job.json")
    ctx = StageContext(stage, job_dir, load_settings(), job.get("options", {}))
    ctx.log("stage started", python=platform.python_version(), pid=os.getpid())
    ctx.log("settings", level=logging.DEBUG, **ctx.settings.as_dict())
    ctx.progress(0.0)
    started = time.perf_counter()
    status, code, message = "ok", 0, ""
    try:
        importlib.import_module(f"lipsy.stages.{stage}").run(ctx)
    except UserError as exc:
        status, code, message = "failed", EXIT_USER_ERROR, str(exc)
        ctx.log(message, level=logging.ERROR)
    except Exception as exc:
        status, code, message = "failed", 1, f"{type(exc).__name__}: {exc}"
        ctx.logger.exception("stage crashed")
    metrics = {
        "stage": stage,
        "status": status,
        "error": message,
        "seconds": round(time.perf_counter() - started, 2),
        "peak_rss_mb": peak_rss_mb(),
    }
    write_json(ctx.out_dir / "metrics.json", metrics)
    ctx.log("stage finished", **metrics)
    return code


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=STAGES)
    parser.add_argument("job_dir", type=Path)
    args = parser.parse_args()
    sys.exit(run_stage(args.stage, args.job_dir.resolve()))


if __name__ == "__main__":
    main()
