# voice-notes

A voice-to-text note app that runs on your own machine. It takes audio files (WAV, MP3, M4A and others) or a microphone recording and transcribes them with a local Whisper model ([faster-whisper](https://github.com/SYSTRAN/faster-whisper), CTranslate2 int8 on CPU). Each transcript is saved as a Markdown note, and notes go into a SQLite full-text index so you can search them.

There is no cloud API. The network is only used once, to download the model weights from the Hugging Face Hub. After that the app works offline.

- **Transcribe** audio files or **record** from the microphone
- **Markdown notes** with a timestamp per segment, plus title, date, duration and detected language
- **Auto-title** from the first sentence and simple **keyword tags** (your own tags are added first)
- **Full-text search** (SQLite FTS5 with Porter stemming and prefix matching), with an optional tag filter
- **Export** to `.txt`, `.md` or `.srt` subtitles
- **CLI** (`transcribe`, `record`, `search`, `list`, `show`, `export`, `reindex`, `models`, `gui`) and a small **Tkinter GUI**

## Setup (Windows, PowerShell)

```powershell
cd voice-notes
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"     # or: pip install -r requirements-lock.txt; pip install -e .
```

- **Python:** built and tested on **Python 3.14.7**. Every dependency had a cp314 or abi3 wheel: faster-whisper 1.2.1, ctranslate2 4.9.2, PyAV 19.0.2, onnxruntime 1.32.0 and numpy 2.5.5. `uv` was not needed. If a future dependency has no wheel for your Python, `uv python install 3.12` followed by `uv venv --python 3.12 .venv` gives you a project-local older interpreter.
- **ffmpeg is not required.** PyAV ships the FFmpeg libraries inside its wheel, and `voice_notes/audio.py` uses them to decode and resample audio.
- **Recording** uses `sounddevice`, whose Windows wheel includes PortAudio. It is installed by the `record` or `dev` extras.

## Models: size and cache location

The first transcription downloads the model from `Systran/faster-whisper-<size>` on the Hugging Face Hub. It is stored in the standard Hugging Face cache:

```
%USERPROFILE%\.cache\huggingface\hub\models--Systran--faster-whisper-<size>\
```

Set `HF_HOME` or `HF_HUB_CACHE` to move the cache. Once a model is cached, the app loads it with `local_files_only=True` and makes no network calls. You can also set `HF_HUB_OFFLINE=1` to be sure. Run `voice-notes models` to see which models are cached.

| model | download (`model.bin` + tokenizer + vocab) | notes |
|---|---|---|
| `tiny` | **75 MB** on disk (model.bin 75,538,270 bytes), measured | fastest; the integration tests use it by default |
| `base` | **142 MB** on disk (model.bin 145,217,532 bytes, SHA-256 checked against the Hub), measured | **default** (`--model` or the `VOICE_NOTES_MODEL` env var changes it) |
| `small` | about 484 MB | not downloaded or tested here |
| `medium` | about 1.5 GB | not downloaded or tested here |
| `large-v3` | about 3.1 GB | not downloaded or tested here |

Sizes for `small`, `medium` and `large-v3` are approximate figures from the Hub listings. I did not verify them on this machine. The `.en` variants are English-only, so they can't detect the language. The model weights are never committed (`*.bin` is in `.gitignore`).

## Usage

```powershell
# transcribe one or more files (language is auto-detected; --language en forces it)
voice-notes transcribe memo.m4a call.mp3 --tag work

# record 30 s from the default microphone, then transcribe
voice-notes record --seconds 30
voice-notes record --list-devices          # choose a device with --device N

voice-notes search thursday                 # full-text search (words are AND-ed, prefix-matched)
voice-notes search --tag errands            # all notes with a tag
voice-notes list
voice-notes show 20261208-0358              # an id or a unique id prefix
voice-notes export 20261208-035843 -f srt -o meeting.srt
voice-notes reindex                         # rebuild index.db from the Markdown files
voice-notes gui                             # Tkinter window
```

`python -m voice_notes ...` works too. Data goes in `%USERPROFILE%\VoiceNotes`, or in `--home DIR` / `VOICE_NOTES_HOME` if you set one:

```
VoiceNotes/
  notes/        one Markdown file per note (the source of truth)
  recordings/   WAVs captured with `record`
  index.db      SQLite + FTS5 index (can be rebuilt with `reindex`)
```

The **GUI** has buttons for "Transcribe file..." and "Record N seconds", a search box, a note list, a preview pane and export buttons for `.txt`, `.md` and `.srt`. Transcription runs on a worker thread, so the window stays responsive while it works.

## Real example

This was produced on this machine with the default `base` model. The input is `tests/fixtures/meeting.wav`, synthetic speech from Windows text-to-speech (see Testing below). Paths are shortened.

```
> voice-notes transcribe tests\fixtures\meeting.wav
Saved note 20261208-035843-the-meeting-with-the-design-te
  title:    The meeting with the design team is moved...
  language: en (p=0.99)
  duration: 4.3 s, transcribed in 2.0 s
  tags:     meeting, design, team, moved, thursday
  file:     ...\VoiceNotes\notes\20261208-035843-the-meeting-with-the-design-te.md

The meeting with the design team is moved to Thursday at 3 o'clock.

> voice-notes search thursday
20261208-035843-the-meeting-with-the-design-te  The meeting with the design team is moved...
    2026-12-08 03:58:43 | 4s | tags: meeting, design, team, moved, thursday
    The meeting with the design team is moved to [Thursday] at 3 ...

> voice-notes export 20261208-035843-the-meeting-with-the-design-te -f srt -o meeting.srt
1
00:00:00,000 --> 00:00:04,000
The meeting with the design team is moved to Thursday at 3 o'clock.
```

A longer run used a 42 s paragraph (`scripts/long_sample.txt`, which `scripts/make_long_sample.ps1` turns into `samples/long.wav`). It was transcribed with `--title "Pump skid update"`, and the whole CLI process took 4.0 s wall clock. This is part of the Markdown note it wrote:

```markdown
# Pump skid update

- **Date:** 2026-12-08 03:59:11
- **Duration:** 0m 42s (42.1 s)
- **Language:** en (p=1.00)
- **Tags:** #update, #pump, #skid, #project, #vibration

## Transcript

**[00:00.000 - 00:02.720]** Project update for the pump skid.

**[00:02.720 - 00:08.160]** The vibration readings on pump 2 are back within limits after the coupling was re-aligned.

**[00:08.160 - 00:13.760]** We still need to order a spare mechanical seal and confirm the delivery date with the supplier.
...
**[00:37.280 - 00:41.920]** to the side team before Friday. That is everything for today.
```

That transcript has one real recognition error: "site team" became "side team".

## Accuracy and speed (measured)

Hardware: Intel laptop CPU with 20 logical threads, no GPU, int8 compute, `beam_size=5`. Command: `python scripts/benchmark.py --models tiny base --repeat 2`. "Time" means transcription only, with the model already loaded. RTF is time ÷ audio length, so lower is faster.

WER normalisation: text is lowercased, punctuation is dropped and the digits 0-10 are spelled out, so "3 o'clock" counts as "three o'clock". Without the digit rule, the three fixtures would score 34/35 words instead of 35/35.

| test audio | model | audio | time | RTF | word accuracy |
|---|---|---|---|---|---|
| 3 clean fixtures (35 words) | tiny | 12.7 s | 1.55 s | 0.12 | **100%** (0 errors) |
| 3 clean fixtures (35 words) | base | 12.7 s | 2.96 s | 0.23 | **100%** (0 errors) |
| same + white noise, 10 dB SNR | tiny | 12.7 s | 1.79 s | 0.14 | 94.3% ("brown fox" became "round box") |
| same + white noise, 10 dB SNR | base | 12.7 s | 3.10 s | 0.24 | 97.1% ("fox" became "box") |
| same + white noise, 0 dB SNR | tiny | 12.7 s | 1.69 s | 0.13 | 91.4% |
| same + white noise, 0 dB SNR | base | 12.7 s | 3.10 s | 0.24 | 88.6% |
| 42 s paragraph (120 words) | tiny | 42.1 s | 1.41 s | 0.033 | 97.5% (3 errors) |
| 42 s paragraph (120 words) | base | 42.1 s | 2.55 s | 0.061 | 96.7% (4 errors) |

Model load took 0.3-0.6 s from the local cache. Detected language was `en` with p ≥ 0.98 on every file. Most of the "errors" on the 42 s paragraph are formatting rather than recognition: "eighty percent" was written as "80%" or "80 percent", and "realigned" as "re-aligned". The one real mistake was "site" heard as "side".

## Testing

```powershell
.\.venv\Scripts\python -m pytest                      # everything (integration runs only if the model is cached)
.\.venv\Scripts\python -m pytest -m "not integration" # no model needed
$env:VOICE_NOTES_TEST_MODEL="base"; .\.venv\Scripts\python -m pytest -m integration
```

- **Test audio uses no human voice.** `scripts/make_fixtures.ps1` drives the Windows built-in text-to-speech engine (`System.Speech`, en-US SAPI voice) to speak three known sentences into 16 kHz mono WAVs. The WAVs (108-162 KB each) and their reference `.txt` files are in `tests/fixtures/`.
- **Unit tests** cover timestamp/duration formatting, auto-title, tags, Markdown rendering and round-trip parsing, `.txt/.md/.srt` export, the SQLite/FTS5 index (search, stemming, prefix matching, tag filters, FTS-syntax safety, replace/remove, rebuild from Markdown), WER, PyAV decoding (WAV, stereo 44.1 kHz, plus M4A/AAC and MP3 encoded on the fly), the CLI, and a GUI smoke test. None of them need the model.
- **The record path** is tested against a fake `sounddevice` module, which feeds a sine wave through the same callback API. The tests cover exact length, falling back to the device's native rate when 16 kHz is refused, the stop event, device listing and the full `record`→transcribe CLI flow. The tests never open a real microphone.
- **Integration tests** (`@pytest.mark.integration`) run the real model on the three fixtures. They check for the expected words and a WER ≤ 25%, then run one end-to-end note creation and search. They are skipped automatically when the model isn't in the cache.

## Limits

- **Accuracy:** the fixtures are clean, synthetic and in a single voice, so the 100% above is a best case. Real speech has accents, crosstalk, room echo and jargon, and accuracy on it will be lower. The noise rows above show `tiny` and `base` slipping on short, similar-sounding words. Use `--model small` or larger for difficult audio, at roughly 3-4x the size and time of `base` (not measured here).
- **CPU speed:** `base` ran at about 0.06-0.23× real time on this machine. The RTF is worse on very short clips because each call has a fixed overhead. Older or low-power CPUs will be slower. There is no streaming or live transcription: a recording is transcribed after it finishes.
- **Numbers and formatting:** Whisper writes digits ("3", "80%") and sometimes hyphenates words. Search still works on the words it does write.
- **Tags** are word-frequency keywords with a stop-word list, not semantic topics.
- **Language detection** needs a multilingual model, which `tiny` and `base` are (`.en` models are not). I only tested it on English.
- **Microphone recording** was tested only with a mocked input device. It has not been run against real hardware here.
- **Compatibility note:** faster-whisper 1.2.1 passes `metadata_errors=` to `av.open`, and PyAV 19 rejects it. This project decodes audio itself and passes faster-whisper a numpy array, so it works with any PyAV version.

## Project layout

```
voice_notes/
  audio.py        PyAV decoding to 16 kHz mono float32, WAV writer
  transcriber.py  faster-whisper wrapper, model cache helpers
  notes.py        Note model, auto-title, tags, Markdown render/parse
  index.py        SQLite + FTS5 index
  export.py       txt / md / srt
  recorder.py     sounddevice recording (backend injectable for tests)
  metrics.py      word error rate
  app.py          shared logic for CLI and GUI
  cli.py, gui.py
scripts/          make_fixtures.ps1, make_long_sample.ps1, benchmark.py
tests/            unit, mocked-recorder, GUI smoke, integration; fixtures/
```

## Licence

Code: MIT, see [LICENSE](LICENSE).
