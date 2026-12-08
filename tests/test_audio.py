"""Audio decoding through PyAV (no speech model needed)."""

import wave

import numpy as np
import pytest

from voice_notes.audio import decode_audio, duration_seconds, write_wav

from conftest import FIXTURES


def _encode_with_pyav(src_samples: np.ndarray, path, codec: str, rate: int = 16000):
    """Encode mono float samples to a compressed file with PyAV (stands in for a phone memo)."""
    import av

    pcm = (np.clip(src_samples, -1, 1) * 32767).astype(np.int16)
    with av.open(str(path), "w") as out:
        stream = out.add_stream(codec, rate=rate)
        stream.layout = "mono"
        frame_size = 1024
        for i in range(0, len(pcm), frame_size):
            chunk = pcm[i:i + frame_size].reshape(1, -1)
            frame = av.AudioFrame.from_ndarray(chunk, format="s16", layout="mono")
            frame.sample_rate = rate
            for packet in stream.encode(frame):
                out.mux(packet)
        for packet in stream.encode(None):
            out.mux(packet)


@pytest.mark.parametrize("name", ["fox", "grocery", "meeting"])
def test_decode_fixture_wav(name):
    path = FIXTURES / f"{name}.wav"
    audio = decode_audio(path)
    with wave.open(str(path)) as wf:
        expected = wf.getnframes() / wf.getframerate()
    assert audio.dtype == np.float32
    assert duration_seconds(audio) == pytest.approx(expected, abs=0.01)
    assert 0.01 < float(np.abs(audio).max()) <= 1.0


def test_decode_resamples_and_downmixes(tmp_path):
    import av

    rate = 44100
    t = np.arange(rate) / rate
    stereo = np.stack([np.sin(2 * np.pi * 440 * t), np.sin(2 * np.pi * 440 * t)]) * 0.5
    path = tmp_path / "stereo44k.wav"
    pcm = (stereo * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm.T.tobytes())
    audio = decode_audio(path)
    assert duration_seconds(audio) == pytest.approx(1.0, abs=0.01)
    assert audio.ndim == 1


@pytest.mark.parametrize("ext, codec", [(".m4a", "aac"), (".mp3", "libmp3lame")])
def test_decode_compressed_formats(tmp_path, ext, codec):
    src = decode_audio(FIXTURES / "fox.wav")
    path = tmp_path / f"fox{ext}"
    _encode_with_pyav(src, path, codec)
    audio = decode_audio(path)
    # encoders add a little priming/padding; length should still be close
    assert duration_seconds(audio) == pytest.approx(duration_seconds(src), abs=0.15)
    # and the waveform should be strongly correlated with the original
    n = min(len(src), len(audio))
    lag = int(np.argmax(np.correlate(audio[:n], src[:4000], mode="valid")[:4000]))
    corr = np.corrcoef(src[: n - lag], audio[lag:n])[0, 1]
    assert corr > 0.9


def test_decode_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        decode_audio(tmp_path / "missing.wav")


def test_write_wav_float_and_int16(tmp_path):
    samples = np.linspace(-1.5, 1.5, 1600, dtype=np.float32)  # out-of-range values get clipped
    p = write_wav(tmp_path / "a.wav", samples)
    with wave.open(str(p)) as wf:
        assert (wf.getnchannels(), wf.getsampwidth(), wf.getframerate(), wf.getnframes()) == (1, 2, 16000, 1600)
    p2 = write_wav(tmp_path / "b.wav", np.zeros(800, dtype=np.int16), sampling_rate=8000)
    with wave.open(str(p2)) as wf:
        assert wf.getframerate() == 8000 and wf.getnframes() == 800
