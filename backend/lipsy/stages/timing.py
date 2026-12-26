"""Stage 5: assemble the dubbed segments onto the original timeline."""

from __future__ import annotations

import logging

import numpy as np

from ..core.timing import plan_timeline
from ..media import audio
from ..media.ffmpeg import ffmpeg
from .base import StageContext

MAX_GAIN = 4.0


def run(ctx: StageContext) -> None:
    cfg = ctx.settings
    lines = ctx.read("voice", "voiced.json")
    duration = ctx.read("ingest", "video_info.json")["duration_s"]
    plan = plan_timeline(
        [line["start"] for line in lines], [line["duration_s"] for line in lines], duration,
        cfg.min_gap_s, cfg.max_stretch, cfg.emergency_stretch,
    )

    voice_dir = ctx.work_dir("voice")
    original, original_rate = audio.load(ctx.work_dir("ingest") / "speech_24k.wav")
    speech = [original[int(s["start"] * original_rate): int(s["end"] * original_rate)]
              for s in lines]
    target_rms = audio.rms(np.concatenate(speech))

    rate = audio.load(voice_dir / lines[0]["file"])[1]
    track = np.zeros(int(round(plan.total_duration * rate)), dtype=np.float32)
    pieces = []
    for place, line in zip(plan.placements, lines, strict=True):
        source = voice_dir / line["file"]
        if place.stretch > 1.001:
            stretched = ctx.out_dir / f"stretched_{place.index:03d}.wav"
            ffmpeg("-i", source, "-filter:a", f"atempo={place.stretch}", stretched)
            source = stretched
        samples, _ = audio.load(source)
        pieces.append(samples)
        ctx.log("placement", level=logging.WARNING if place.action == "overflow" else logging.INFO,
                **place.as_dict())

    gain = min(MAX_GAIN, target_rms / max(audio.rms(np.concatenate(pieces)), 1e-6))
    for place, samples in zip(plan.placements, pieces, strict=True):
        begin = int(place.start * rate)
        chunk = (samples * gain)[: max(0, track.size - begin)]
        track[begin: begin + chunk.size] += chunk
    audio.save(ctx.out_dir / "dubbed.wav", track, rate)
    ctx.log("track assembled", total_s=plan.total_duration, video_s=duration,
            held_frame_s=round(plan.extension, 3), gain=round(gain, 3),
            target_rms=round(target_rms, 4), peak=round(audio.peak(track), 4))
    if plan.extension > duration * 0.05:
        ctx.log("dub is much longer than the video; the last frame will be held",
                level=logging.WARNING, extension_s=round(plan.extension, 2))
    ctx.write("plan.json", {
        "total_duration": plan.total_duration,
        "video_duration": duration,
        "placements": [p.as_dict() for p in plan.placements],
    })
    ctx.progress(1.0)
