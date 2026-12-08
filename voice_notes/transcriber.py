"""Thin wrapper around faster-whisper (CTranslate2 Whisper, runs on CPU, offline)."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from voice_notes.audio import SAMPLE_RATE, decode_audio, duration_seconds

DEFAULT_MODEL = os.environ.get("VOICE_NOTES_MODEL", "base")

# Approximate download sizes of the CTranslate2 conversions on the Hugging Face Hub
# (Systran/faster-whisper-<size>, model.bin, float16 weights). See README.
MODEL_SIZES_MB = {
    "tiny": 75,
    "tiny.en": 75,
    "base": 145,
    "base.en": 145,
    "small": 484,
    "small.en": 484,
    "medium": 1530,
    "large-v3": 3090,
}


@dataclass
class Segment:
    start: float
    end: float
    text: str


@dataclass
class Transcript:
    segments: list[Segment]
    language: str
    language_probability: float
    duration: float
    model: str = ""
    elapsed: float = 0.0  # wall-clock seconds spent transcribing (excludes model load)
    extra: dict = field(default_factory=dict)

    @property
    def text(self) -> str:
        return " ".join(s.text.strip() for s in self.segments if s.text.strip())


def hf_cache_dir() -> Path:
    """Where huggingface_hub stores downloaded models (respects HF_HOME / HF_HUB_CACHE)."""
    if os.environ.get("HF_HUB_CACHE"):
        return Path(os.environ["HF_HUB_CACHE"])
    home = os.environ.get("HF_HOME") or os.path.join(Path.home(), ".cache", "huggingface")
    return Path(home) / "hub"


def model_is_cached(model: str = DEFAULT_MODEL) -> bool:
    """True if the faster-whisper model is already on disk (or ``model`` is a local dir)."""
    if Path(model).is_dir():
        return (Path(model) / "model.bin").exists()
    repo = hf_cache_dir() / f"models--Systran--faster-whisper-{model}" / "snapshots"
    return any((snap / "model.bin").exists() for snap in repo.glob("*")) if repo.exists() else False


class Transcriber:
    """Loads the model lazily and transcribes files or numpy arrays."""

    def __init__(self, model: str = DEFAULT_MODEL, device: str = "cpu", compute_type: str = "int8",
                 cpu_threads: int = 0):
        self.model_name = model
        self.device = device
        self.compute_type = compute_type
        self.cpu_threads = cpu_threads
        self._model = None
        self.load_seconds = 0.0

    def _load(self):
        if self._model is None:
            from faster_whisper import WhisperModel

            t0 = time.perf_counter()
            # If the model is already cached, never touch the network.
            local_only = model_is_cached(self.model_name)
            self._model = WhisperModel(self.model_name, device=self.device, compute_type=self.compute_type,
                                       cpu_threads=self.cpu_threads, local_files_only=local_only)
            self.load_seconds = time.perf_counter() - t0
        return self._model

    def transcribe(self, audio, language: str | None = None, beam_size: int = 5,
                   vad_filter: bool = False) -> Transcript:
        """``audio`` is a path or a mono float32 numpy array at 16 kHz."""
        if isinstance(audio, (str, Path)):
            audio = decode_audio(audio)
        model = self._load()
        t0 = time.perf_counter()
        segments_iter, info = model.transcribe(audio, language=language, beam_size=beam_size,
                                               vad_filter=vad_filter)
        segments = [Segment(float(s.start), float(s.end), s.text.strip()) for s in segments_iter]
        elapsed = time.perf_counter() - t0
        return Transcript(
            segments=segments,
            language=info.language,
            language_probability=float(info.language_probability),
            duration=duration_seconds(audio, SAMPLE_RATE),
            model=self.model_name,
            elapsed=elapsed,
        )
