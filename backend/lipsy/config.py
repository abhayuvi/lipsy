"""Central configuration. Every tunable is overridable with a ``LIPSY_<NAME>`` env var."""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    models_dir: Path = ROOT / "models"
    jobs_dir: Path = ROOT / "jobs"
    wav2lip_repo: Path = ROOT / "third_party" / "Wav2Lip"
    frontend_dist: Path = ROOT / "frontend" / "dist"

    # Input contract
    max_duration_s: float = 120.0
    recommended_duration_s: float = 60.0
    min_duration_s: float = 2.0
    max_long_side: int = 1280
    max_short_side: int = 720
    fps: int = 25
    max_upload_mb: int = 500

    # Models
    whisper_model: str = "large-v3-turbo"
    asr_device: str = "auto"  # auto | cpu | cuda
    lipsync_device: str = "auto"  # auto | cpu | cuda | mps
    tts_threads: int = 4
    voice_device: str = "auto"  # auto | cpu | cuda
    source_language: str = "en"
    target_language: str = "es"
    spanish_voice: str = "es_MX-claude-high"
    tts_max_speed: float = 1.15
    knn_topk: int = 4
    knn_vc_repo: Path = ROOT / "third_party" / "knn-vc"

    # Segmentation and timing
    split_pause_s: float = 0.6
    max_segment_s: float = 12.0
    min_gap_s: float = 0.08
    max_stretch: float = 1.10
    emergency_stretch: float = 1.15

    # Face checks
    face_min_score: float = 0.75
    face_score_drop: float = 0.15
    max_yaw_deg: float = 30.0
    min_usable_face_ratio: float = 0.2
    face_pad_bottom: float = 0.08

    # Lipsync and output
    lipsync_batch: int = 16
    quality_check: bool = True
    keep_work_files: bool = True

    @property
    def yunet_path(self) -> Path:
        return self.models_dir / "face" / "yunet.onnx"

    @property
    def wav2lip_path(self) -> Path:
        return self.models_dir / "lipsync" / "wav2lip_gan.pth"

    @property
    def whisper_path(self) -> Path:
        return self.models_dir / "whisper" / f"{self.whisper_model}.pt"

    @property
    def translate_dir(self) -> Path:
        return self.models_dir / "translate" / "opus-en-es-ct2"

    @property
    def tts_dir(self) -> Path:
        return self.models_dir / "tts" / f"vits-piper-{self.spanish_voice}"

    @property
    def wavlm_path(self) -> Path:
        return self.models_dir / "voice" / "WavLM-Large.pt"

    @property
    def vocoder_path(self) -> Path:
        return self.models_dir / "voice" / "prematch_g_02500000.pt"

    def required_assets(self) -> dict[str, Path]:
        return {
            "whisper": self.whisper_path,
            "translation": self.translate_dir / "model.bin",
            "spanish_tts": self.tts_dir,
            "voice_encoder": self.wavlm_path,
            "voice_vocoder": self.vocoder_path,
            "knn_vc_code": self.knn_vc_repo / "matcher.py",
            "face_detector": self.yunet_path,
            "lipsync": self.wav2lip_path,
            "wav2lip_code": self.wav2lip_repo / "models",
        }

    def as_dict(self) -> dict:
        return {k: str(v) if isinstance(v, Path) else v for k, v in asdict(self).items()}


def load_settings() -> Settings:
    overrides: dict = {}
    for field in fields(Settings):
        raw = os.environ.get(f"LIPSY_{field.name.upper()}")
        if raw is None:
            continue
        default = field.default
        if isinstance(default, bool):
            overrides[field.name] = raw.lower() in {"1", "true", "yes", "on"}
        elif isinstance(default, Path):
            overrides[field.name] = Path(raw).expanduser().resolve()
        else:
            overrides[field.name] = type(default)(raw)
    return Settings(**overrides)
