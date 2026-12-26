"""Stage 5: convert the stock Spanish speech into the speaker's voice with kNN-VC.

Every frame of the Spanish audio is rebuilt from the closest sounding frames of the
speaker's own English speech (WavLM features), then vocoded with HiFi-GAN.
"""

from __future__ import annotations

import json
import sys
import time

import librosa

from ..errors import LipsyError, UserError
from ..media import audio
from .base import StageContext

RATE = 16000


def load_converter(ctx: StageContext):
    import torch

    cfg = ctx.settings
    for path in (cfg.wavlm_path, cfg.vocoder_path, cfg.knn_vc_repo / "matcher.py"):
        if not path.exists():
            raise UserError(f"Voice conversion file missing: {path}. Run download_models.sh")
    sys.path.insert(0, str(cfg.knn_vc_repo))  # upstream code, cloned at a pinned commit
    from hifigan.models import Generator
    from hifigan.utils import AttrDict
    from matcher import KNeighborsVC
    from wavlm.WavLM import WavLM, WavLMConfig

    device = cfg.voice_device
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    try:
        # weights_only refuses to execute arbitrary pickled code from a downloaded file.
        encoder = torch.load(cfg.wavlm_path, map_location="cpu", weights_only=True)
        wavlm = WavLM(WavLMConfig(encoder["cfg"]))
        wavlm.load_state_dict(encoder["model"])
        settings = AttrDict(json.loads(
            (cfg.knn_vc_repo / "hifigan" / "config_v1_wavlm.json").read_text()))
        vocoder = Generator(settings)
        vocoder.load_state_dict(
            torch.load(cfg.vocoder_path, map_location="cpu", weights_only=True)["generator"])
    except Exception as exc:
        raise LipsyError(f"Could not load the voice conversion models: {exc}") from exc
    vocoder.remove_weight_norm()
    converter = KNeighborsVC(wavlm.to(device), vocoder.to(device), settings, device)
    ctx.log("knn-vc loaded", device=device,
            wavlm_parameters=sum(p.numel() for p in wavlm.parameters()),
            vocoder_parameters=sum(p.numel() for p in vocoder.parameters()))
    return torch, converter


def run(ctx: StageContext) -> None:
    lines = ctx.read("tts", "synthesised.json")
    torch, converter = load_converter(ctx)

    def features(samples):
        return converter.get_features(torch.from_numpy(samples), vad_trigger_level=0)

    reference, rate = audio.load(ctx.work_dir("asr") / "reference.wav")
    if rate != RATE:
        raise LipsyError(f"Voice reference must be {RATE} Hz, got {rate}")
    started = time.perf_counter()
    pool = features(reference).cpu()
    ctx.log("speaker voice indexed", reference_s=round(reference.size / RATE, 2),
            frames=int(pool.shape[0]), dimensions=int(pool.shape[1]),
            seconds=round(time.perf_counter() - started, 2))

    output = []
    for i, line in enumerate(lines):
        ctx.progress(i / len(lines), f"line {i + 1} of {len(lines)}")
        started = time.perf_counter()
        source, source_rate = audio.load(ctx.work_dir("tts") / line["file"])
        source = librosa.resample(source, orig_sr=source_rate, target_sr=RATE)
        query = features(source)
        converted = converter.match(
            query, pool, topk=min(ctx.settings.knn_topk, pool.shape[0]), tgt_loudness_db=None
        ).numpy()
        audio.save(ctx.out_dir / line["file"], converted, RATE)
        seconds = converted.size / RATE
        ctx.log("line converted", index=line["index"], query_frames=int(query.shape[0]),
                duration_s=round(seconds, 3), rms=round(audio.rms(converted), 4),
                peak=round(audio.peak(converted), 4),
                inference_s=round(time.perf_counter() - started, 3))
        output.append({**line, "duration_s": round(seconds, 3)})
    ctx.write("voiced.json", output)
    ctx.progress(1.0)
