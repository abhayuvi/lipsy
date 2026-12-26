"""Stage 10: measure the result (round-trip WER, timing drift) and write a report."""

from __future__ import annotations

from ..core.metrics import word_error_rate
from ..media.ffmpeg import ffmpeg
from .asr import load_whisper
from .base import StageContext


def run(ctx: StageContext) -> None:
    voiced = ctx.read("voice", "voiced.json")
    plan = ctx.read("timing", "plan.json")
    wav = ctx.out_dir / "dubbed_16k.wav"
    ffmpeg("-i", ctx.work_dir("timing") / "dubbed.wav", "-ac", "1", "-ar", "16000", wav)
    model, device = load_whisper(ctx)
    ctx.progress(0.3, "transcribing the dub")
    from ..media import audio

    heard = model.transcribe(
        audio.load(wav)[0], language=ctx.settings.target_language, fp16=device == "cuda",
        condition_on_previous_text=False,
    )["text"].strip()
    intended = " ".join(line["spoken_text"] for line in voiced)
    placements = plan["placements"]
    report = {
        "round_trip_wer": round(word_error_rate(intended, heard), 3),
        "intended_text": intended,
        "heard_text": heard,
        "max_start_delay_s": max(p["delay"] for p in placements),
        "max_stretch": max(p["stretch"] for p in placements),
        "overflowed_lines": sum(p["action"] == "overflow" for p in placements),
        "held_frame_s": round(plan["total_duration"] - plan["video_duration"], 3),
        "face": ctx.read("faces", "summary.json"),
        "lines": [
            {"index": line["index"], "source": line["text"], "translation": line["spoken_text"],
             "source_s": round(line["end"] - line["start"], 3), "dub_s": p["duration"],
             "delta_s": round(p["duration"] - (line["end"] - line["start"]), 3)}
            for line, p in zip(voiced, placements, strict=True)
        ],
    }
    ctx.log("quality report", **{k: v for k, v in report.items() if k != "lines"})
    ctx.write("report.json", report)
    ctx.progress(1.0)
