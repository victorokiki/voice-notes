"""Transcribe the synthetic fixtures with one or more models and report WER and speed.

Usage:  python scripts/benchmark.py --models tiny base
Runs fully offline once the models are cached.
"""

from __future__ import annotations

import argparse
import os
import platform
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from voice_notes.audio import decode_audio  # noqa: E402
from voice_notes.metrics import word_errors  # noqa: E402
from voice_notes.transcriber import Transcriber, model_is_cached  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["tiny", "base"])
    ap.add_argument("--repeat", type=int, default=1, help="repeat each file N times, report the best time")
    ap.add_argument("--noise-snr", type=float, default=None,
                    help="add white noise at this SNR in dB (seeded) to stress-test the model")
    args = ap.parse_args()

    print(f"CPU: {platform.processor() or platform.machine()} | logical cores: {os.cpu_count()} | "
          f"Python {platform.python_version()}")
    wavs = sorted(FIXTURES.glob("*.wav"))
    if args.noise_snr is not None:
        print(f"Adding white noise at {args.noise_snr:g} dB SNR")
    for model in args.models:
        if not model_is_cached(model):
            print(f"\n[{model}] not cached - skipping (run `voice-notes models` / see README)")
            continue
        tr = Transcriber(model=model)
        tr._load()
        print(f"\n[{model}] int8 on CPU, model load {tr.load_seconds:.2f} s")
        print(f"{'file':10s} {'audio s':>7s} {'time s':>7s} {'RTF':>5s} {'lang':>4s} {'WER':>6s}  transcript")
        tot_err = tot_words = 0
        tot_audio = tot_time = 0.0
        for wav in wavs:
            ref = (wav.with_suffix(".txt")).read_text(encoding="utf-8").strip()
            audio = decode_audio(wav)
            if args.noise_snr is not None:
                rng = np.random.default_rng(0)
                signal_power = float(np.mean(audio ** 2))
                noise_power = signal_power / (10 ** (args.noise_snr / 10))
                audio = (audio + rng.normal(0, np.sqrt(noise_power), audio.shape)).astype(np.float32)
            best = None
            for _ in range(args.repeat):
                t = tr.transcribe(audio)
                best = t if best is None or t.elapsed < best.elapsed else best
            err, n = word_errors(ref, best.text)
            tot_err += err
            tot_words += n
            tot_audio += best.duration
            tot_time += best.elapsed
            print(f"{wav.stem:10s} {best.duration:7.2f} {best.elapsed:7.2f} {best.elapsed / best.duration:5.2f} "
                  f"{best.language:>4s} {err / n:6.1%}  {best.text}")
        print(f"{'TOTAL':10s} {tot_audio:7.2f} {tot_time:7.2f} {tot_time / tot_audio:5.2f} {'':>4s} "
              f"{tot_err / tot_words:6.1%}  ({tot_err} errors / {tot_words} words, "
              f"word accuracy {1 - tot_err / tot_words:.1%})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
