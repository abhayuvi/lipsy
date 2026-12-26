"""Thin, logged wrappers around ffmpeg and ffprobe."""

from __future__ import annotations

import json
import logging
import shlex
import shutil
import subprocess
import time
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

from ..errors import MediaError
from ..logging_setup import log

logger = logging.getLogger("lipsy.ffmpeg")
TIMEOUT_S = 900  # no single command on a two minute clip should come close


@lru_cache(maxsize=1)
def binaries() -> tuple[str, str]:
    """Return (ffmpeg, ffprobe), preferring the system install."""
    system = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if all(system):
        return system  # type: ignore[return-value]
    from static_ffmpeg import run

    return run.get_or_fetch_platform_executables_else_raise()


def _execute(cmd: list[str]) -> str:
    log(logger, "exec", level=logging.DEBUG, command=shlex.join(cmd))
    started = time.perf_counter()
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, errors="replace", timeout=TIMEOUT_S
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaError(f"{Path(cmd[0]).name} timed out after {TIMEOUT_S}s") from exc
    elapsed = round(time.perf_counter() - started, 3)
    if result.returncode != 0:
        log(logger, "command failed", level=logging.ERROR, stderr=result.stderr[-4000:])
        raise MediaError(f"{Path(cmd[0]).name} failed: {result.stderr.strip()[-500:]}")
    log(logger, "done", level=logging.DEBUG, seconds=elapsed, stderr=result.stderr[-1500:])
    return result.stdout


def ffmpeg(*args: str | Path) -> None:
    _execute([binaries()[0], "-hide_banner", "-nostdin", "-y", *map(str, args)])


@dataclass
class MediaInfo:
    duration_s: float
    width: int
    height: int
    fps: float
    has_video: bool
    has_audio: bool
    video_codec: str | None
    audio_codec: str | None

    def as_dict(self) -> dict:
        return asdict(self)


def probe(path: Path) -> MediaInfo:
    raw = json.loads(
        _execute(
            [binaries()[1], "-v", "error", "-print_format", "json",
             "-show_format", "-show_streams", str(path)]
        )
    )
    streams = raw.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    num, _, den = str(video.get("avg_frame_rate", "0/1")).partition("/")
    return MediaInfo(
        duration_s=float(raw.get("format", {}).get("duration") or 0.0),
        width=int(video.get("width") or 0),
        height=int(video.get("height") or 0),
        fps=float(num) / float(den or 1) if float(den or 1) else 0.0,
        has_video=bool(video),
        has_audio=bool(audio),
        video_codec=video.get("codec_name"),
        audio_codec=audio.get("codec_name"),
    )
