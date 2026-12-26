"""Stage 9: join the lipsynced video with the dubbed audio."""

from __future__ import annotations

from ..media.ffmpeg import ffmpeg, probe
from .base import StageContext


def run(ctx: StageContext) -> None:
    output = ctx.job_dir / "output" / "result.mp4"
    plan = ctx.read("timing", "plan.json")
    length = f"{plan['total_duration']:.3f}"
    output.parent.mkdir(exist_ok=True)
    ffmpeg(
        "-i", ctx.work_dir("lipsync") / "video_lipsynced.mp4",
        "-i", ctx.work_dir("timing") / "dubbed.wav",
        "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
        "-af", f"apad=whole_dur={length}", "-t", length,
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart",
        "-metadata", "comment=AI-dubbed: synthetic voice and regenerated mouth movements",
        output,
    )
    info = probe(output).as_dict()
    ctx.log("final video", bytes=output.stat().st_size, **info)
    ctx.write("result.json", info)
    ctx.progress(1.0)
