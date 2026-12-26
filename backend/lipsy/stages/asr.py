"""Stage 2: transcribe the source speech and cut a voice reference sample."""

from __future__ import annotations

import logging

import numpy as np

from ..core.segments import Word, group_words
from ..errors import UserError
from ..media import audio
from .base import StageContext

RECOMMENDED_REFERENCE_S = 30.0


def load_whisper(ctx: StageContext):
    import torch
    import whisper

    cfg = ctx.settings
    if not cfg.whisper_path.exists():
        raise UserError(f"Whisper weights missing: {cfg.whisper_path}. Run download_models.sh")
    device = cfg.asr_device
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    ctx.log("loading whisper", model=cfg.whisper_model, device=device)
    return whisper.load_model(str(cfg.whisper_path), device=device), device


def build_reference(samples: np.ndarray, rate: int, segments) -> np.ndarray:
    """All of the speaker's speech, silences removed: the voice to convert into."""
    pieces = [samples[int(s.start * rate): int(s.end * rate)] for s in segments]
    return np.concatenate(pieces)


def run(ctx: StageContext) -> None:
    cfg = ctx.settings
    ingest = ctx.work_dir("ingest")
    model, device = load_whisper(ctx)
    ctx.progress(0.2, "transcribing")
    samples, rate = audio.load(ingest / "speech_16k.wav")
    result = model.transcribe(
        samples, language=cfg.source_language, task="transcribe", word_timestamps=True,
        fp16=device == "cuda", condition_on_previous_text=False, verbose=False,
    )

    words: list[Word] = []
    for raw in result["segments"]:
        rejected = raw["no_speech_prob"] > 0.6 and raw["avg_logprob"] < -1.0
        ctx.log(
            "whisper segment", id=raw["id"], start=raw["start"], end=raw["end"],
            text=raw["text"], avg_logprob=round(raw["avg_logprob"], 3),
            no_speech_prob=round(raw["no_speech_prob"], 3),
            compression_ratio=round(raw["compression_ratio"], 3),
            temperature=raw["temperature"], rejected_as_hallucination=rejected,
        )
        if rejected:
            continue
        for w in raw.get("words", []):
            words.append(Word(w["word"], float(w["start"]), float(w["end"]),
                              float(w["probability"])))
            ctx.log("word", level=logging.DEBUG, text=w["word"], start=w["start"],
                    end=w["end"], probability=round(float(w["probability"]), 3))
    ctx.write("whisper_raw.json", result)

    segments = [s for s in group_words(words, cfg.split_pause_s, cfg.max_segment_s) if s.text]
    if not segments:
        raise UserError("No speech was detected in the video")
    for seg in segments:
        ctx.log("utterance", **seg.as_dict())
    ctx.write("segments.json", [s.as_dict() for s in segments])

    reference = build_reference(samples, rate, segments)
    audio.save(ctx.out_dir / "reference.wav", reference, rate)
    spoken = sum(s.end - s.start for s in segments)
    ctx.log("voice reference cut", seconds=round(reference.size / rate, 2),
            rms=round(audio.rms(reference), 4), peak=round(audio.peak(reference), 4),
            total_speech_s=round(spoken, 2))
    if spoken < RECOMMENDED_REFERENCE_S:
        ctx.log("under 30 s of speech: voice similarity will be weaker", level=logging.WARNING,
                speech_s=round(spoken, 2))
    ctx.progress(1.0)
