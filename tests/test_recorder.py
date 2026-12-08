"""Record path tested with a fake sounddevice module: the real microphone is never opened."""

import threading
import wave

import numpy as np
import pytest

from voice_notes import cli
from voice_notes.recorder import list_input_devices, record


class FakeInputStream:
    """Mimics sounddevice.InputStream: calls ``callback`` from a background thread."""

    instances = []

    def __init__(self, samplerate, channels, dtype, device, blocksize, callback, reject_rates=()):
        if samplerate in reject_rates:
            raise RuntimeError("Invalid sample rate")
        self.samplerate, self.channels, self.device = samplerate, channels, device
        self.blocksize, self.callback = blocksize, callback
        self._stop = threading.Event()
        self.blocks_sent = 0
        FakeInputStream.instances.append(self)

    def _run(self):
        t = 0
        while not self._stop.is_set():
            n = self.blocksize
            ts = (np.arange(t, t + n) / self.samplerate).astype(np.float32)
            block = (0.3 * np.sin(2 * np.pi * 440 * ts)).reshape(n, 1).astype(np.float32)
            self.callback(block, n, None, None)
            self.blocks_sent += 1
            t += n
            self._stop.wait(0.001)  # much faster than real time

    def __enter__(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._thread.join(timeout=2)


class FakeSoundDevice:
    def __init__(self, reject_rates=(), native_rate=48000):
        self.reject_rates = reject_rates
        self.native_rate = native_rate

    def InputStream(self, **kwargs):  # noqa: N802 - mirrors the sounddevice API
        return FakeInputStream(reject_rates=self.reject_rates, **kwargs)

    def query_devices(self, device=None, kind=None):
        devices = [
            {"name": "Fake Speakers", "max_input_channels": 0, "default_samplerate": 48000.0},
            {"name": "Fake Microphone", "max_input_channels": 1, "default_samplerate": float(self.native_rate)},
        ]
        if kind == "input":
            return devices[1]
        return devices


def _wav_info(path):
    with wave.open(str(path)) as wf:
        return wf.getframerate(), wf.getnframes(), wf.getnchannels()


def test_record_writes_exact_length(tmp_path):
    out = record(1.5, tmp_path / "rec.wav", backend=FakeSoundDevice())
    rate, frames, channels = _wav_info(out)
    assert (rate, frames, channels) == (16000, 24000, 1)


def test_record_falls_back_to_native_rate(tmp_path):
    out = record(0.5, tmp_path / "rec.wav", backend=FakeSoundDevice(reject_rates=(16000,), native_rate=48000))
    assert _wav_info(out)[:2] == (48000, 24000)


def test_record_stop_event(tmp_path):
    stop = threading.Event()
    stop.set()
    out = record(30, tmp_path / "rec.wav", backend=FakeSoundDevice(), stop_event=stop)
    assert _wav_info(out)[1] < 30 * 16000


def test_record_rejects_non_positive(tmp_path):
    with pytest.raises(ValueError):
        record(0, tmp_path / "x.wav", backend=FakeSoundDevice())


def test_list_input_devices():
    assert list_input_devices(FakeSoundDevice()) == [(1, "Fake Microphone")]


def test_cli_record_then_transcribe(tmp_path, fake_transcriber, capsys):
    args = cli.build_parser().parse_args(["record", "--seconds", "1", "--home", str(tmp_path), "--tag", "memo"])
    assert cli.cmd_record(args, transcriber=fake_transcriber, backend=FakeSoundDevice()) == 0
    wavs = list((tmp_path / "recordings").glob("*.wav"))
    assert len(wavs) == 1 and _wav_info(wavs[0])[1] == 16000
    assert fake_transcriber.calls and fake_transcriber.calls[0][0] == wavs[0]
    notes = list((tmp_path / "notes").glob("*.md"))
    assert len(notes) == 1
    out = capsys.readouterr().out
    assert "Saved note" in out and "memo" in out


def test_cli_record_no_transcribe(tmp_path, fake_transcriber):
    target = tmp_path / "only.wav"
    args = cli.build_parser().parse_args(["record", "-s", "0.25", "--home", str(tmp_path), "-o", str(target),
                                          "--no-transcribe"])
    assert cli.cmd_record(args, transcriber=fake_transcriber, backend=FakeSoundDevice()) == 0
    assert target.exists()
    assert fake_transcriber.calls == []


def test_cli_list_devices(capsys):
    args = cli.build_parser().parse_args(["record", "--list-devices"])
    assert cli.cmd_record(args, backend=FakeSoundDevice()) == 0
    assert "Fake Microphone" in capsys.readouterr().out
