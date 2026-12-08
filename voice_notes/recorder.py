"""Microphone recording via sounddevice (PortAudio).

The ``backend`` argument lets tests pass a fake module with the same small surface
(``InputStream``, ``query_devices``) so no real microphone is ever opened in tests.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path

import numpy as np

from voice_notes.audio import SAMPLE_RATE, write_wav


def _default_backend():
    import sounddevice  # noqa: PLC0415 - optional dependency, imported only when recording

    return sounddevice


def list_input_devices(backend=None) -> list[tuple[int, str]]:
    sd = backend or _default_backend()
    devices = sd.query_devices()
    return [(i, d["name"]) for i, d in enumerate(devices) if d.get("max_input_channels", 0) > 0]


def record(seconds: float, out_path: str | Path, samplerate: int = SAMPLE_RATE, device=None,
           backend=None, stop_event: threading.Event | None = None, blocksize: int = 1024) -> Path:
    """Record mono audio for ``seconds`` (or until ``stop_event`` is set) and save a 16-bit WAV."""
    if seconds <= 0:
        raise ValueError("seconds must be > 0")
    sd = backend or _default_backend()
    frames_needed = int(round(seconds * samplerate))
    chunks: list[np.ndarray] = []
    captured = 0
    done = threading.Event()

    def callback(indata, frames, time_info, status):  # runs on the audio thread
        nonlocal captured
        if done.is_set():
            return
        block = np.asarray(indata, dtype=np.float32).reshape(len(indata), -1)[:, 0].copy()
        take = min(len(block), frames_needed - captured)
        chunks.append(block[:take])
        captured += take
        if captured >= frames_needed:
            done.set()

    try:
        stream = sd.InputStream(samplerate=samplerate, channels=1, dtype="float32", device=device,
                                blocksize=blocksize, callback=callback)
    except Exception:
        # Some drivers (e.g. WASAPI) refuse 16 kHz; fall back to the device's native rate.
        # The saved WAV keeps that rate and decode_audio() resamples it later.
        native = int(sd.query_devices(device, "input")["default_samplerate"])
        if native == samplerate:
            raise
        samplerate = native
        frames_needed = int(round(seconds * samplerate))
        stream = sd.InputStream(samplerate=samplerate, channels=1, dtype="float32", device=device,
                                blocksize=blocksize, callback=callback)

    with stream:
        deadline = time.monotonic() + seconds + 2.0  # small grace period for driver latency
        while not done.is_set():
            if stop_event is not None and stop_event.is_set():
                break
            if time.monotonic() > deadline:
                break
            done.wait(0.05)
    done.set()

    audio = np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)
    return write_wav(out_path, audio, samplerate)
