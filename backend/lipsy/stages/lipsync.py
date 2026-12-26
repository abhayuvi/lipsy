"""Stage 7: redraw the mouth region with Wav2Lip, streaming frames to keep memory flat."""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import time

import cv2
import numpy as np

from ..core.mel import SAMPLE_RATE, chunk_for_frame, melspectrogram
from ..errors import LipsyError, UserError
from ..media import audio
from ..media.ffmpeg import binaries, ffmpeg
from .base import StageContext

SIZE = 96


def load_model(ctx: StageContext):
    import torch

    cfg = ctx.settings
    if not cfg.wav2lip_path.exists() or not (cfg.wav2lip_repo / "models").is_dir():
        raise UserError("Wav2Lip weights or code missing. Run download_models.sh")
    device = cfg.lipsync_device
    if device == "auto":
        device = ("cuda" if torch.cuda.is_available()
                  else "mps" if torch.backends.mps.is_available() else "cpu")
    sys.path.insert(0, str(cfg.wav2lip_repo))
    from models.wav2lip import Wav2Lip  # provided by the cloned upstream repository

    try:
        # weights_only refuses to execute arbitrary pickled code from a downloaded file.
        checkpoint = torch.load(cfg.wav2lip_path, map_location="cpu", weights_only=True)
        state = checkpoint.get("state_dict", checkpoint)
        model = Wav2Lip()
        model.load_state_dict({k.replace("module.", ""): v for k, v in state.items()})
    except Exception as exc:
        raise LipsyError(f"Could not load Wav2Lip checkpoint safely: {exc}") from exc
    model = model.to(device).eval()
    ctx.log("wav2lip loaded", device=device,
            parameters=sum(p.numel() for p in model.parameters()))
    return torch, model, device


def blend_mask(height: int, width: int) -> np.ndarray:
    """Opaque over the mouth, fading out above the nose and at the crop edges."""
    rows = np.clip((np.arange(height) / height - 0.40) / 0.15, 0, 1)
    edge_x, edge_y = max(1, width // 10), max(1, height // 20)
    rows *= np.clip((height - np.arange(height)) / edge_y, 0, 1)
    cols = np.clip(np.minimum(np.arange(width) + 1, width - np.arange(width)) / edge_x, 0, 1)
    return (rows[:, None] * cols[None, :])[..., None].astype(np.float32)


def watermark(frame: np.ndarray) -> None:
    scale = frame.shape[0] / 900
    origin = (int(12 * scale) + 4, frame.shape[0] - int(14 * scale) - 4)
    for colour, thickness in (((0, 0, 0), 4), ((255, 255, 255), 1)):
        cv2.putText(frame, "AI DUBBED", origin, cv2.FONT_HERSHEY_SIMPLEX, scale, colour,
                    thickness, cv2.LINE_AA)


def run(ctx: StageContext) -> None:
    cfg = ctx.settings
    ingest = ctx.work_dir("ingest")
    boxes = ctx.read("faces", "boxes.json")
    total_duration = ctx.read("timing", "plan.json")["total_duration"]

    wav16 = ctx.out_dir / "dubbed_16k.wav"
    ffmpeg("-i", ctx.work_dir("timing") / "dubbed.wav", "-ac", "1", "-ar", str(SAMPLE_RATE), wav16)
    mel = melspectrogram(audio.load(wav16)[0])
    ctx.log("mel spectrogram", shape=list(mel.shape), min=round(float(mel.min()), 3),
            max=round(float(mel.max()), 3), mean=round(float(mel.mean()), 3))
    torch, model, device = load_model(ctx)

    video = cv2.VideoCapture(str(ingest / "video.mp4"))
    width = int(video.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(video.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = max(len(boxes), int(round(total_duration * cfg.fps)))
    target = ctx.out_dir / "video_lipsynced.mp4"
    encoder_log = open(ctx.out_dir / "encoder.log", "w", encoding="utf-8")  # noqa: SIM115
    encoder = subprocess.Popen(
        [binaries()[0], "-hide_banner", "-loglevel", "warning", "-y", "-f", "rawvideo",
         "-pix_fmt", "bgr24", "-s", f"{width}x{height}", "-r", str(cfg.fps), "-i", "-", "-an",
         "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", str(target)],
        stdin=subprocess.PIPE, stdout=encoder_log, stderr=encoder_log,
    )

    pending: list[tuple[int, np.ndarray, list | None]] = []
    redrawn, batches, last = 0, 0, None

    def flush() -> None:
        nonlocal redrawn, batches
        chosen = [(i, frame, box) for i, frame, box in pending if box]
        if chosen:
            started = time.perf_counter()
            faces = np.stack([cv2.resize(f[y1:y2, x1:x2], (SIZE, SIZE))
                              for _, f, (x1, y1, x2, y2) in chosen]).astype(np.float32) / 255
            masked = faces.copy()
            masked[:, SIZE // 2:] = 0
            images = torch.from_numpy(np.concatenate((masked, faces), axis=3)).permute(0, 3, 1, 2)
            sounds = torch.from_numpy(
                np.stack([chunk_for_frame(mel, i, cfg.fps) for i, _, _ in chosen])
            ).unsqueeze(1)
            with torch.inference_mode():
                predicted = model(sounds.to(device), images.to(device))
            predicted = (predicted.permute(0, 2, 3, 1).cpu().numpy() * 255).astype(np.float32)
            for (_, frame, (x1, y1, x2, y2)), patch in zip(chosen, predicted, strict=True):
                patch = cv2.resize(patch, (x2 - x1, y2 - y1), interpolation=cv2.INTER_CUBIC)
                mask = blend_mask(y2 - y1, x2 - x1)
                region = frame[y1:y2, x1:x2].astype(np.float32)
                frame[y1:y2, x1:x2] = np.clip(
                    patch * mask + region * (1 - mask), 0, 255).astype(np.uint8)
            redrawn += len(chosen)
            batches += 1
            ctx.log("lipsync batch", batch=batches, frames=[chosen[0][0], chosen[-1][0]],
                    size=len(chosen), inference_s=round(time.perf_counter() - started, 3),
                    output_mean=round(float(predicted.mean()), 2),
                    output_std=round(float(predicted.std()), 2))
        for _, frame, _ in pending:
            if ctx.options.get("watermark", True):
                watermark(frame)
            encoder.stdin.write(frame.tobytes())
        pending.clear()

    try:
        for i in range(total):
            ok, frame = video.read()
            if ok:
                last = frame.copy()
                box = boxes[i] if i < len(boxes) else None
            else:  # dub runs past the video: hold the final frame
                if last is None:
                    raise LipsyError("No frames could be read")
                frame, box = last.copy(), boxes[-1]
            pending.append((i, frame, box))
            if len(pending) >= cfg.lipsync_batch:
                flush()
                ctx.progress(i / total, f"frame {i + 1} of {total}")
        flush()
        encoder.stdin.close()
        if encoder.wait() != 0:
            raise LipsyError("Video encoding failed; see encoder.log")
    finally:
        video.release()
        if encoder.poll() is None:
            encoder.kill()
        encoder_log.close()
    ctx.log("lipsync complete", frames=total, redrawn=redrawn, passed_through=total - redrawn,
            size_mb=round(os.path.getsize(target) / 1e6, 2), level=logging.INFO)
    ctx.write("summary.json", {"frames": total, "redrawn": redrawn})
    ctx.progress(1.0)
