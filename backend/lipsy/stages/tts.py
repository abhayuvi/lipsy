"""Stage 4: speak the Spanish lines in a stock voice (Piper via sherpa-onnx).

Spanish usually runs longer than English. An overrunning line is first spoken a
little faster, then replaced by a shorter translation candidate. The speaker's
own voice is applied by the next stage, which keeps these durations.
"""

from __future__ import annotations

import logging
import time

import numpy as np

from ..core.timing import slot_for
from ..errors import LipsyError, UserError
from ..media import audio
from .base import StageContext


def load_tts(ctx: StageContext):
    import sherpa_onnx

    root = ctx.settings.tts_dir
    model = next(root.glob("*.onnx"), None) if root.is_dir() else None
    if model is None:
        raise UserError(f"Spanish voice missing: {root}. Run download_models.sh")
    config = sherpa_onnx.OfflineTtsConfig(
        model=sherpa_onnx.OfflineTtsModelConfig(
            vits=sherpa_onnx.OfflineTtsVitsModelConfig(
                model=str(model), tokens=str(root / "tokens.txt"),
                data_dir=str(root / "espeak-ng-data"),
            ),
            num_threads=ctx.settings.tts_threads,
        )
    )
    if not config.validate():
        raise LipsyError("sherpa-onnx rejected the TTS configuration")
    ctx.log("tts loaded", voice=root.name)
    return sherpa_onnx.OfflineTts(config)


def run(ctx: StageContext) -> None:
    cfg = ctx.settings
    lines = ctx.read("translate", "translations.json")
    duration = ctx.read("ingest", "video_info.json")["duration_s"]
    tts = load_tts(ctx)
    starts = [line["start"] for line in lines]

    def synthesise(text: str, speed: float) -> tuple[np.ndarray, int]:
        started = time.perf_counter()
        result = tts.generate(text, sid=0, speed=speed)
        samples = np.asarray(result.samples, dtype=np.float32)
        if samples.size == 0:
            raise LipsyError(f"TTS returned no audio for {text!r}")
        trimmed = audio.trim_silence(samples, result.sample_rate)
        ctx.log("synthesised", text=text, speed=round(speed, 3), sample_rate=result.sample_rate,
                raw_s=round(samples.size / result.sample_rate, 3),
                trimmed_s=round(trimmed.size / result.sample_rate, 3),
                rms=round(audio.rms(trimmed), 4), peak=round(audio.peak(trimmed), 4),
                inference_s=round(time.perf_counter() - started, 3))
        return trimmed, result.sample_rate

    output = []
    for i, line in enumerate(lines):
        ctx.progress(i / len(lines), f"line {i + 1} of {len(lines)}")
        slot = slot_for(starts, i, duration, cfg.min_gap_s)
        limit = slot * cfg.max_stretch  # the timing stage can still absorb this much
        text, speed = line["translation"], 1.0
        samples, rate = synthesise(text, speed)
        if samples.size / rate > limit:
            speed = min(cfg.tts_max_speed, samples.size / rate / slot)
            samples, rate = synthesise(text, speed)
        if samples.size / rate > limit:
            shorter = sorted(
                (c["text"] for c in line["candidates"] if len(c["text"]) < len(text)), key=len
            )
            ctx.log("line overruns its slot, trying shorter translations", index=i,
                    slot_s=round(slot, 3), got_s=round(samples.size / rate, 3),
                    options=len(shorter))
            for candidate in shorter[:3]:
                alternative, _ = synthesise(candidate, speed)
                if alternative.size < samples.size:
                    samples, text = alternative, candidate
                if samples.size / rate <= limit:
                    break
        path = ctx.out_dir / f"segment_{i:03d}.wav"
        audio.save(path, samples, rate)
        spoken = samples.size / rate
        ctx.log("line spoken", index=i, text=text, speed=round(speed, 3),
                duration_s=round(spoken, 3), slot_s=round(slot, 3), ratio=round(spoken / slot, 3),
                level=logging.WARNING if spoken > limit else logging.INFO)
        output.append({**line, "spoken_text": text, "file": path.name, "speed": round(speed, 3),
                       "duration_s": round(spoken, 3)})
    ctx.write("synthesised.json", output)
    ctx.progress(1.0)
