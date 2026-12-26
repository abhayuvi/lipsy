"""Command line entry point: ``lipsy check | serve | run <video>``."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from .config import load_settings
from .logging_setup import setup_logging
from .pipeline.orchestrator import Orchestrator
from .pipeline.store import JobStore, now


def check() -> int:
    missing = 0
    for name, path in load_settings().required_assets().items():
        ok = path.exists()
        missing += not ok
        print(f"{'ok     ' if ok else 'MISSING'} {name:16} {path}")
    return 1 if missing else 0


def serve(port: int) -> int:
    import uvicorn

    from .api.app import create_app

    # Loopback only: the app has no authentication.
    uvicorn.run(create_app(), host="127.0.0.1", port=port, log_level="warning")
    return 0


def run(video: Path, output: Path | None, watermark: bool) -> int:
    settings = load_settings()
    setup_logging(settings.jobs_dir / "_server", "cli")
    store = JobStore(settings.jobs_dir)
    job, target = store.create(video.name, video.suffix.lower(),
                               {"watermark": watermark, "consent_given_at": now()})
    shutil.copyfile(video, target)
    status = Orchestrator(store, settings).run_job(job["id"])
    result = store.path(job["id"]) / "output" / "result.mp4"
    if status != "completed":
        print(f"{status}: {store.get(job['id'])['error']}\nLogs: {store.path(job['id'])}/logs")
        return 1
    if output:
        shutil.copyfile(result, output)
    print(f"Done: {output or result}")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(prog="lipsy", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="verify model files are present")
    server = commands.add_parser("serve", help="start the web app")
    server.add_argument("--port", type=int, default=8000)
    runner = commands.add_parser("run", help="dub one video from the command line")
    runner.add_argument("video", type=Path)
    runner.add_argument("-o", "--output", type=Path)
    runner.add_argument("--no-watermark", action="store_true")
    runner.add_argument("--i-have-consent", action="store_true", required=True,
                        help="confirm the speaker agreed to voice and face synthesis")
    args = parser.parse_args()
    if args.command == "check":
        sys.exit(check())
    if args.command == "serve":
        sys.exit(serve(args.port))
    sys.exit(run(args.video, args.output, not args.no_watermark))


if __name__ == "__main__":
    main()
