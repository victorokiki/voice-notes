"""Runs the real faster-whisper model on the synthetic TTS fixtures.

Skipped automatically when the model is not in the local Hugging Face cache, so the
unit tests stay offline and fast. Select/deselect with ``-m integration`` /
``-m "not integration"``. Choose the model with VOICE_NOTES_TEST_MODEL (default: tiny).
"""

import os

import pytest

from voice_notes.metrics import normalize, wer
from voice_notes.transcriber import Transcriber, model_is_cached

from conftest import FIXTURES

MODEL = os.environ.get("VOICE_NOTES_TEST_MODEL", "tiny")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not model_is_cached(MODEL), reason=f"faster-whisper model '{MODEL}' not downloaded"),
]

EXPECTED_WORDS = {
    "fox": {"quick", "brown", "fox", "jumps", "lazy", "dog"},
    "grocery": {"milk", "eggs", "bread", "home", "work"},
    "meeting": {"meeting", "design", "team", "thursday"},
}


@pytest.fixture(scope="module")
def transcriber():
    return Transcriber(model=MODEL)


@pytest.mark.parametrize("name", sorted(EXPECTED_WORDS))
def test_transcript_contains_expected_words(transcriber, name):
    result = transcriber.transcribe(FIXTURES / f"{name}.wav", language=None)
    words = set(normalize(result.text))
    missing = EXPECTED_WORDS[name] - words
    assert not missing, f"missing {missing} in {result.text!r}"
    assert result.language == "en"
    assert result.segments and result.segments[0].start >= 0
    assert result.duration > 2

    reference = (FIXTURES / f"{name}.txt").read_text(encoding="utf-8")
    assert wer(reference, result.text) <= 0.25, result.text


def test_end_to_end_note(tmp_path, transcriber):
    from voice_notes.app import VoiceNotes

    app = VoiceNotes(home=tmp_path, transcriber=transcriber)
    note, md_path = app.transcribe_file(FIXTURES / "meeting.wav")
    assert md_path.exists()
    assert note.title.lower().startswith("the meeting with the design team")
    assert app.search("thursday")[0][0].id == note.id
    app.close()
