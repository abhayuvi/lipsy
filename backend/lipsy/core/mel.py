"""Mel spectrogram matching the parameters Wav2Lip was trained with (hparams.py upstream)."""

from __future__ import annotations

import librosa
import numpy as np
from scipy import signal

SAMPLE_RATE = 16000
N_FFT = 800
HOP = 200
N_MELS = 80
FMIN, FMAX = 55, 7600
PREEMPHASIS = 0.97
MIN_LEVEL_DB, REF_LEVEL_DB = -100.0, 20.0
MAX_ABS = 4.0
MEL_STEP = 16  # spectrogram columns fed to the model per video frame


def melspectrogram(wav: np.ndarray) -> np.ndarray:
    emphasised = signal.lfilter([1, -PREEMPHASIS], [1], wav)
    spectrum = np.abs(librosa.stft(y=emphasised, n_fft=N_FFT, hop_length=HOP, win_length=N_FFT))
    basis = librosa.filters.mel(sr=SAMPLE_RATE, n_fft=N_FFT, n_mels=N_MELS, fmin=FMIN, fmax=FMAX)
    floor = 10 ** (MIN_LEVEL_DB / 20)
    decibels = 20 * np.log10(np.maximum(floor, basis @ spectrum)) - REF_LEVEL_DB
    scaled = 2 * MAX_ABS * ((decibels - MIN_LEVEL_DB) / -MIN_LEVEL_DB) - MAX_ABS
    return np.clip(scaled, -MAX_ABS, MAX_ABS).astype(np.float32)


def chunk_for_frame(mel: np.ndarray, frame: int, fps: float) -> np.ndarray:
    """The 80x16 window starting at a video frame, clamped to the end of the audio."""
    if mel.shape[1] < MEL_STEP:
        mel = np.pad(mel, ((0, 0), (0, MEL_STEP - mel.shape[1])), mode="edge")
    start = min(int(frame * (SAMPLE_RATE / HOP) / fps), mel.shape[1] - MEL_STEP)
    return mel[:, start: start + MEL_STEP]
