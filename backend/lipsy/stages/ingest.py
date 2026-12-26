"""Stage 1: validate the upload and normalise it to the input contract."""

from __future__ import annotations

from ..errors import UserError
from ..media.ffmpeg import ffmpeg, probe
from .base import StageContext


def run(ctx: StageContext) -> None:
    cfg = ctx.settings
    source = next((ctx.job_dir / "input").glob("original.*"), None)
    if source is None:
        raise UserError("No input video found")
    original = probe(source)
    ctx.log("input probed", file=source.name, bytes=source.stat().st_size, **original.as_dict())
    if not original.has_video:
        raise UserError("The file has no video stream")
    if not original.has_audio:
        raise UserError("The video has no audio track, so there is no speech to dub")

    ctx.progress(0.2, "normalising video")
    video = ctx.out_dir / "video.mp4"
    landscape = original.width >= original.height
    max_w, max_h = (cfg.max_long_side, cfg.max_short_side)
    if not landscape:
        max_w, max_h = max_h, max_w
    # ffmpeg applies rotation metadata before filtering. Only ever scale down.
    scale = (
        f"scale=w='min({max_w},iw)':h='min({max_h},ih)':force_original_aspect_ratio=decrease,"
        "scale=trunc(iw/2)*2:trunc(ih/2)*2"
    )
    ffmpeg("-i", source, "-an", "-vf", f"fps={cfg.fps},{scale},format=yuv420p",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", video)

    # Browser recordings often lack a duration, so measure the normalised file.
    normalised = probe(video)
    if normalised.duration_s > cfg.max_duration_s:
        raise UserError(
            f"Video is {normalised.duration_s:.0f}s long; the limit is {cfg.max_duration_s:.0f}s"
        )
    if normalised.duration_s < cfg.min_duration_s:
        raise UserError(f"Video is shorter than {cfg.min_duration_s:.0f}s")
    if normalised.duration_s > cfg.recommended_duration_s:
        ctx.log("longer than the recommended length; processing will be slow", level=30,
                duration_s=normalised.duration_s)

    ctx.progress(0.8, "extracting audio")
    ffmpeg("-i", source, "-vn", "-ac", "1", "-ar", "16000", ctx.out_dir / "speech_16k.wav")
    ffmpeg("-i", source, "-vn", "-ac", "1", "-ar", "24000", ctx.out_dir / "speech_24k.wav")
    ctx.write("video_info.json", {
        "original": original.as_dict(),
        "normalised": normalised.as_dict(),
        "duration_s": normalised.duration_s,
    })
    ctx.progress(1.0)
