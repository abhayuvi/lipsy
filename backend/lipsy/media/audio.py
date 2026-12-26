"""Waveform helpers shared by the audio stages."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf


def load(path: Path) -> tuple[np.ndarray, int]:
    samples, rate = sf.read(str(path), dtype="float32", always_2d=True)
    return samples.mean(axis=1), rate


def save(path: Path, samples: np.ndarray, rate: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), np.clip(samples, -1.0, 1.0), rate, subtype="PCM_16")


def rms(samples: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(samples)))) if samples.size else 0.0


def peak(samples: np.ndarray) -> float:
    return float(np.max(np.abs(samples))) if samples.size else 0.0


def trim_silence(samples: np.ndarray, rate: int, threshold_db: float = -42.0) -> np.ndarray:
    """Cut leading and trailing silence, keeping a 30 ms margin."""
    window = max(1, rate // 100)
    if samples.size < window:
        return samples
    usable = samples[: samples.size // window * window].reshape(-1, window)
    level = np.sqrt(np.mean(np.square(usable), axis=1))
    loud = np.nonzero(level > max(level.max(), 1e-9) * 10 ** (threshold_db / 20))[0]
    if loud.size == 0:
        return samples
    margin = 3
    start = max(0, loud[0] - margin) * window
    end = min(len(usable), loud[-1] + 1 + margin) * window
    return samples[start:end]
