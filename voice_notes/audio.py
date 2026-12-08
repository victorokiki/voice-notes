"""Audio decoding and WAV writing.

Decoding uses PyAV (FFmpeg libraries bundled inside the PyAV wheel), so no system
ffmpeg is needed. We decode ourselves instead of handing a path to faster-whisper
because faster-whisper 1.2.1 calls ``av.open(..., metadata_errors=...)``, a keyword
that newer PyAV releases (19.x) no longer accept.
"""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16_000
SUPPORTED_EXTENSIONS = {".wav", ".mp3", ".m4a", ".mp4", ".aac", ".flac", ".ogg", ".opus", ".webm"}


def decode_audio(path: str | Path, sampling_rate: int = SAMPLE_RATE) -> np.ndarray:
    """Decode any audio file PyAV understands into mono float32 at ``sampling_rate``."""
    import av  # imported lazily so unit tests that never touch audio stay fast

    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(path)

    resampler = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=sampling_rate)
    chunks: list[np.ndarray] = []
    with av.open(str(path), mode="r") as container:
        if not container.streams.audio:
            raise ValueError(f"No audio stream in {path}")
        for frame in container.decode(audio=0):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1))
        for out in resampler.resample(None):  # flush buffered samples
            chunks.append(out.to_ndarray().reshape(-1))

    if not chunks:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(chunks).astype(np.float32) / 32768.0


def write_wav(path: str | Path, samples: np.ndarray, sampling_rate: int = SAMPLE_RATE) -> Path:
    """Write mono samples (float in [-1, 1] or int16) to a 16-bit PCM WAV file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = np.asarray(samples)
    if data.ndim > 1:
        data = data.mean(axis=1)
    if data.dtype != np.int16:
        data = (np.clip(data.astype(np.float32), -1.0, 1.0) * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sampling_rate)
        wf.writeframes(data.tobytes())
    return path


def duration_seconds(samples: np.ndarray, sampling_rate: int = SAMPLE_RATE) -> float:
    return float(len(samples)) / float(sampling_rate)
